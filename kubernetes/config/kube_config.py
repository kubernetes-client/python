# Copyright 2018 The Kubernetes Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import annotations

import atexit
import base64
import copy
import datetime
import json
import logging
import os
import platform
import ssl
import subprocess
import tempfile
from collections.abc import Callable, Mapping
from typing import IO, Any, Literal, NamedTuple, overload

import oauthlib.oauth2.rfc6749.errors
import urllib3
import urllib3.util
import yaml
from requests.adapters import HTTPAdapter
from requests_oauthlib import OAuth2Session
from urllib3.util.ssl_ import create_urllib3_context

from kubernetes.client import ApiClient, Configuration
from kubernetes.config.exec_provider import ExecProvider

from .config_exception import ConfigException
from .dateutil import UTC, format_rfc3339, parse_rfc3339

try:
    import google.auth
    import google.auth.transport.requests
    google_auth_available = True
except ImportError:
    google_auth_available = False



EXPIRY_SKEW_PREVENTION_DELAY = datetime.timedelta(minutes=5)
KUBE_CONFIG_DEFAULT_LOCATION = os.environ.get('KUBECONFIG', '~/.kube/config')
ENV_KUBECONFIG_PATH_SEPARATOR = ';' if platform.system() == 'Windows' else ':'
_temp_files: dict[str, str] = {}


class _PartialChainAdapter(HTTPAdapter):
    # lets the IdP CA be a leaf or intermediate, like kubectl

    def init_poolmanager(self, *args: Any, **kwargs: Any) -> None:
        kwargs['ssl_context'] = _partial_chain_context()
        super().init_poolmanager(*args, **kwargs)

    def proxy_manager_for(self, proxy: str, **proxy_kwargs: Any) -> Any:
        proxy_kwargs['ssl_context'] = _partial_chain_context()
        return super().proxy_manager_for(proxy, **proxy_kwargs)


def _partial_chain_context() -> ssl.SSLContext:
    ssl_context = create_urllib3_context()
    ssl_context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    return ssl_context


def _cleanup_temp_files() -> None:
    global _temp_files
    for temp_file in _temp_files.values():
        try:
            os.remove(temp_file)
        except OSError:
            pass
    _temp_files = {}


def _create_temp_file_with_content(
        content: str | bytes,
        temp_file_path: str | os.PathLike[str] | None = None,
        force_recreate: bool = False) -> str:
    if len(_temp_files) == 0:
        atexit.register(_cleanup_temp_files)
    # Because we may change context several times, try to remember files we
    # created and reuse them at a small memory cost.
    content_key = str(content)
    if not force_recreate and content_key in _temp_files:
        return _temp_files[content_key]
    if temp_file_path and not os.path.isdir(temp_file_path):
        os.makedirs(name=temp_file_path)
    fd, name = tempfile.mkstemp(dir=temp_file_path)
    os.close(fd)
    _temp_files[content_key] = name
    with open(name, 'wb') as f:
        f.write(content.encode() if isinstance(content, str) else content)
    return name


def _is_expired(expiry: str | datetime.datetime) -> bool:
    return ((parse_rfc3339(expiry) - EXPIRY_SKEW_PREVENTION_DELAY) <=
            datetime.datetime.now(tz=UTC))


class FileOrData:
    """Utility class to read content of obj[%data_key_name] or file's
     content of obj[%file_key_name] and represent it as file or data.
     Note that the data is preferred. The obj[%file_key_name] will be used iff
     obj['%data_key_name'] is not set or empty. Assumption is file content is
     raw data and data field is base64 string. The assumption can be changed
     with base64_file_content flag. If set to False, the content of the file
     will assumed to be base64 and read as is. The default True value will
     result in base64 encode of the file content after read."""

    def __init__(self, obj: Mapping[str, Any] | ConfigNode | None,
                 file_key_name: str | None,
                 data_key_name: str | None = None,
                 file_base_path: str = "",
                 base64_file_content: bool = True,
                 temp_file_path: str | os.PathLike[str] | None = None) -> None:
        if not data_key_name and file_key_name is not None:
            data_key_name = file_key_name + "-data"
        self._file: str | None = None
        self._data: Any = None
        self._base64_file_content = base64_file_content
        self._temp_file_path = temp_file_path
        if not obj:
            return
        if data_key_name is not None and data_key_name in obj:
            self._data = obj[data_key_name]
        elif file_key_name is not None and file_key_name in obj:
            self._file = os.path.normpath(
                os.path.join(file_base_path, obj[file_key_name]))

    def as_file(self) -> str | None:
        """If obj[%data_key_name] exists, return name of a file with base64
        decoded obj[%data_key_name] content otherwise obj[%file_key_name]."""
        if not self._file and self._data:
            self._write_file()

            if self._file and not os.path.isfile(self._file):
                self._write_file(force_rewrite=True)
        if self._file and not os.path.isfile(self._file):
            raise ConfigException("File does not exist: %s" % self._file)
        return self._file

    def as_data(self) -> Any:
        """If obj[%data_key_name] exists, Return obj[%data_key_name] otherwise
        base64 encoded string of obj[%file_key_name] file content."""
        if not self._data and self._file:
            with open(self._file) as f:
                if self._base64_file_content:
                    self._data = bytes.decode(
                        base64.standard_b64encode(str.encode(f.read())))
                else:
                    self._data = f.read()
        return self._data

    def _write_file(self, force_rewrite: bool = False) -> None:
        if self._data is None:
            return
        if self._base64_file_content:
            if isinstance(self._data, str):
                content = self._data.encode()
            else:
                content = self._data
            self._file = _create_temp_file_with_content(
                base64.standard_b64decode(content), self._temp_file_path, force_recreate=force_rewrite)
        else:
            self._file = _create_temp_file_with_content(
                self._data, self._temp_file_path, force_recreate=force_rewrite)


class CommandToken(NamedTuple):
    token: str
    expiry: datetime.datetime


class CommandTokenSource:
    def __init__(self, cmd: str, args: list[str],
                 tokenKey: str | None, expiryKey: str | None) -> None:
        self._cmd = cmd
        self._args = args
        if not tokenKey:
            self._tokenKey = '{.access_token}'
        else:
            self._tokenKey = tokenKey
        if not expiryKey:
            self._expiryKey = '{.token_expiry}'
        else:
            self._expiryKey = expiryKey

    def token(self) -> CommandToken:
        fullCmd = self._cmd + (" ") + " ".join(self._args)
        process = subprocess.Popen(
            [self._cmd] + self._args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True)
        (stdout, stderr) = process.communicate()
        exit_code = process.wait()
        if exit_code != 0:
            msg = 'cmd-path: process returned %d' % exit_code
            msg += "\nCmd: %s" % fullCmd
            stderr = stderr.strip()
            if stderr:
                msg += '\nStderr: %s' % stderr
            raise ConfigException(msg)
        try:
            data = json.loads(stdout)
        except ValueError as de:
            raise ConfigException(
                'exec: failed to decode process output: %s' % de)
        return CommandToken(
            token=data['credential']['access_token'],
            expiry=parse_rfc3339(data['credential']['token_expiry']))


class KubeConfigLoader:
    token: str
    expiry: datetime.datetime
    host: str
    ssl_ca_cert: str | None
    cert_file: str | None
    key_file: str | None
    verify_ssl: bool
    tls_server_name: str
    proxy: str

    def __init__(self, config_dict: ConfigNode | dict[str, Any] | None,
                 active_context: str | None = None,
                 get_google_credentials: Callable[[], Any] | None = None,
                 config_base_path: str | None = "",
                 config_persister: Callable[[], None] | None = None,
                 temp_file_path: str | os.PathLike[str] | None = None) -> None:

        if config_dict is None:
            raise ConfigException(
                'Invalid kube-config. '
                'Expected config_dict to not be None.')
        elif isinstance(config_dict, ConfigNode):
            self._config = config_dict
        else:
            self._config = ConfigNode('kube-config', config_dict)

        self._current_context: ConfigNode
        self._user: ConfigNode | None = None
        self._cluster: ConfigNode
        self.set_active_context(active_context)
        self._config_base_path = config_base_path
        self._config_persister = config_persister
        self._temp_file_path = temp_file_path

        def _refresh_credentials_with_cmd_path() -> CommandToken:
            if self._user is None:
                raise ConfigException('Invalid kube-config. Missing user.')
            config = self._user['auth-provider']['config']
            cmd = config['cmd-path']
            if len(cmd) == 0:
                raise ConfigException(
                    'missing access token cmd '
                    '(cmd-path is an empty string in your kubeconfig file)')
            if 'scopes' in config and config['scopes'] != "":
                raise ConfigException(
                    'scopes can only be used '
                    'when kubectl is using a gcp service account key')
            args = []
            if 'cmd-args' in config:
                args = config['cmd-args'].split()
            else:
                fields = config['cmd-path'].split()
                cmd = fields[0]
                args = fields[1:]

            commandTokenSource = CommandTokenSource(
                cmd, args,
                config.safe_get('token-key'),
                config.safe_get('expiry-key'))
            return commandTokenSource.token()

        def _refresh_credentials() -> Any:
            # Refresh credentials using cmd-path
            if (self._user is not None and
                'auth-provider' in self._user and
                'config' in self._user['auth-provider'] and
                    'cmd-path' in self._user['auth-provider']['config']):
                return _refresh_credentials_with_cmd_path()
            
            # Make the Google auth block optional.
            if google_auth_available:
                credentials: Any
                credentials, project_id = google.auth.default(scopes=[
                    'https://www.googleapis.com/auth/cloud-platform',
                    'https://www.googleapis.com/auth/userinfo.email'
                ])
                request = google.auth.transport.requests.Request()
                credentials.refresh(request)
                return credentials
            else:
                return None
            
        self._get_google_credentials: Callable[[], Any]
        if get_google_credentials:
            self._get_google_credentials = get_google_credentials
        else:
            self._get_google_credentials = _refresh_credentials

    def set_active_context(self, context_name: str | None = None) -> None:
        if context_name is None:
            context_name = self._config['current-context']
        self._current_context = self._config['contexts'].get_with_name(
            context_name)
        if (self._current_context['context'].safe_get('user') and
                self._config.safe_get('users')):
            user = self._config['users'].get_with_name(
                self._current_context['context']['user'], safe=True)
            if user:
                self._user = user['user']
            else:
                self._user = None
        else:
            self._user = None
        self._cluster = self._config['clusters'].get_with_name(
            self._current_context['context']['cluster'])['cluster']

    def _load_authentication(self) -> None:
        """Read authentication from kube-config user section if exists.

        This function goes through various authentication methods in user
        section of kube-config and stops if it finds a valid authentication
        method. The order of authentication methods is:

            1. auth-provider (gcp, azure, oidc)
            2. token field (point to a token file)
            3. exec provided plugin
            4. username/password
        """
        if not self._user:
            return
        if self._load_auth_provider_token():
            return
        if self._load_user_token():
            return
        if self._load_from_exec_plugin():
            return
        self._load_user_pass_token()

    def _load_auth_provider_token(self) -> str | None:
        if self._user is None or 'auth-provider' not in self._user:
            return None
        provider = self._user['auth-provider']
        if 'name' not in provider:
            return None
        if provider['name'] == 'gcp':
            return self._load_gcp_token(provider)
        if provider['name'] == 'oidc':
            return self._load_oid_token(provider)
        return None



    def _load_gcp_token(self, provider: ConfigNode) -> str:
        if (('config' not in provider) or
                ('access-token' not in provider['config']) or
                ('expiry' in provider['config'] and
                 _is_expired(provider['config']['expiry']))):
            # token is not available or expired, refresh it
            self._refresh_gcp_token()

        self.token = "Bearer %s" % provider['config']['access-token']
        if 'expiry' in provider['config']:
            self.expiry = parse_rfc3339(provider['config']['expiry'])
        return self.token

    def _refresh_gcp_token(self) -> None:
        if self._user is None:
            return
        if 'config' not in self._user['auth-provider']:
            self._user['auth-provider'].value['config'] = {}
        provider = self._user['auth-provider']['config']
        credentials = self._get_google_credentials()
        provider.value['access-token'] = credentials.token
        provider.value['expiry'] = format_rfc3339(credentials.expiry)
        if self._config_persister:
            self._config_persister()

    def _decode_jwt_token(self, token: str) -> dict[str, Any] | None:
        reserved_characters = frozenset(["=", "+", "/"])

        if any(char in token for char in reserved_characters):
            # Invalid jwt, as it contains url-unsafe chars
            return None

        parts = token.split('.')
        if len(parts) != 3:  # Not a valid JWT
            return None

        padding = (4 - len(parts[1]) % 4) * '='
        if len(padding) == 3:
            # According to spec, 3 padding characters cannot occur
            # in a valid jwt
            # https://tools.ietf.org/html/rfc7515#appendix-C
            return None

        decoded: dict[str, Any] = json.loads(
            base64.urlsafe_b64decode(parts[1] + padding).decode('utf-8')
        )
        return decoded

    def _load_oid_token(self, provider: ConfigNode) -> str | None:
        if 'config' not in provider:
            return None

        jwt_attributes = self._decode_jwt_token(provider['config']['id-token'])
        if jwt_attributes is None:
            return None

        expire = jwt_attributes.get('exp')

        if ((expire is not None) and
            (_is_expired(datetime.datetime.fromtimestamp(expire,
                                                         tz=UTC)))):
            self._refresh_oidc(provider)

            if self._config_persister:
                self._config_persister()

            jwt_attributes = self._decode_jwt_token(
                provider['config']['id-token']) or {}
            expire = jwt_attributes.get('exp')

        if expire is not None:
            self.expiry = datetime.datetime.fromtimestamp(expire, tz=UTC)
        else:
            self.__dict__.pop('expiry', None)

        self.token = "Bearer %s" % provider['config']['id-token']

        return self.token

    def _refresh_oidc(self, provider: ConfigNode) -> None:
        ca_cert: str | None = None

        if 'idp-certificate-authority-data' in provider['config']:
            cert = base64.b64decode(
                provider['config']['idp-certificate-authority-data']
            ).decode('utf-8')

            # Use the shared temp-file helper instead of reopening a
            # NamedTemporaryFile by name, which fails with PermissionError
            # on Windows while the original handle is still open.
            ca_cert = _create_temp_file_with_content(cert)

        elif 'idp-certificate-authority' in provider['config']:
            ca_cert = provider['config']['idp-certificate-authority']

        with OAuth2Session(
            client_id=provider['config']['client-id'],
            auto_refresh_kwargs={
                'client_id': provider['config']['client-id'],
                'client_secret': provider['config']['client-secret']
            }
        ) as request:
            if ca_cert:
                request.mount('https://', _PartialChainAdapter())

            response = request.get(
                "%s/.well-known/openid-configuration"
                % provider['config']['idp-issuer-url'],
                verify=ca_cert
            )

            if response.status_code != 200:
                return

            oidc_config = response.json()
            request.auto_refresh_url = oidc_config['token_endpoint']

            try:
                refresh = request.refresh_token(
                    token_url=oidc_config['token_endpoint'],
                    refresh_token=provider['config']['refresh-token'],
                    auth=(provider['config']['client-id'],
                          provider['config']['client-secret']),
                    verify=ca_cert
                )
            except oauthlib.oauth2.rfc6749.errors.InvalidClientIdError:
                return

        provider['config'].value['id-token'] = refresh['id_token']
        provider['config'].value['refresh-token'] = refresh['refresh_token']

    def _load_from_exec_plugin(self) -> bool | None:
        if self._user is None or 'exec' not in self._user:
            return None
        try:
            base_path = self._get_base_path(self._cluster.path)
            status = ExecProvider(self._user['exec'], base_path, self._cluster).run()
            if 'token' in status:
                self.token = "Bearer %s" % status['token']
            elif 'clientCertificateData' in status:
                # https://kubernetes.io/docs/reference/access-authn-authz/authentication/#input-and-output-formats
                # Plugin has provided certificates instead of a token.
                if 'clientKeyData' not in status:
                    logging.error('exec: missing clientKeyData field in '
                                  'plugin output')
                    return None
                self.cert_file = FileOrData(
                    status, None,
                    data_key_name='clientCertificateData',
                    file_base_path=base_path,
                    base64_file_content=False,
                    temp_file_path=self._temp_file_path).as_file()
                self.key_file = FileOrData(
                    status, None,
                    data_key_name='clientKeyData',
                    file_base_path=base_path,
                    base64_file_content=False,
                    temp_file_path=self._temp_file_path).as_file()
            else:
                logging.error('exec: missing token or clientCertificateData '
                              'field in plugin output')
                return None
            if 'expirationTimestamp' in status:
                self.expiry = parse_rfc3339(status['expirationTimestamp'])
            return True
        except Exception as e:
            logging.error(str(e))
            return None

    def _load_user_token(self) -> bool | None:
        if self._user is None:
            return None
        base_path = self._get_base_path(self._user.path)
        token = FileOrData(
            self._user, 'tokenFile', 'token',
            file_base_path=base_path,
            base64_file_content=False,
            temp_file_path=self._temp_file_path).as_data()
        # A token file written by `kubectl create token` or `echo ... > file`
        # ends with a newline, which is not part of the token, and a header
        # value containing it is rejected by urllib3. Strip before testing, so
        # a whitespace-only file behaves like an empty one and the loader falls
        # through to the other auth methods. An unquoted numeric `token:` in
        # the kubeconfig arrives as an int, so stringify before stripping.
        if token is not None:
            token = str(token).strip()
        if token:
            self.token = "Bearer %s" % token
            return True
        return None

    def _load_user_pass_token(self) -> bool | None:
        if (self._user is not None and
                'username' in self._user and 'password' in self._user):
            token = urllib3.util.make_headers(
                basic_auth=(self._user['username'] + ':' +
                            self._user['password'])).get('authorization')
            if token is not None:
                self.token = token
            return True
        return None

    def _get_base_path(self, config_path: str | None) -> str:
        if self._config_base_path is not None:
            return self._config_base_path
        if config_path is not None:
            return os.path.abspath(os.path.dirname(config_path))
        return ""

    def _load_cluster_info(self) -> None:
        if 'server' in self._cluster:
            self.host = self._cluster['server'].rstrip('/')
            if self.host.startswith("https"):
                base_path = self._get_base_path(self._cluster.path)
                self.ssl_ca_cert = FileOrData(
                    self._cluster, 'certificate-authority',
                    file_base_path=base_path,
                    temp_file_path=self._temp_file_path).as_file()
                if 'cert_file' not in self.__dict__:
                    # cert_file could have been provided by
                    # _load_from_exec_plugin; only load from the _user
                    # section if we need it.
                    self.cert_file = FileOrData(
                        self._user, 'client-certificate',
                        file_base_path=base_path,
                        temp_file_path=self._temp_file_path).as_file()
                    self.key_file = FileOrData(
                        self._user, 'client-key',
                        file_base_path=base_path,
                        temp_file_path=self._temp_file_path).as_file()
        if 'insecure-skip-tls-verify' in self._cluster:
            self.verify_ssl = not self._cluster['insecure-skip-tls-verify']
        if 'tls-server-name' in self._cluster:
            self.tls_server_name = self._cluster['tls-server-name']
        if 'proxy-url' in self._cluster:
            self.proxy = self._cluster['proxy-url']

    def _set_config(self, client_configuration: Configuration) -> None:
        if 'token' in self.__dict__:
            client_configuration.api_key['BearerToken'] = self.token

            def _refresh_api_key(client_configuration: Configuration) -> None:
                if ('expiry' in self.__dict__ and _is_expired(self.expiry)):
                    self._load_authentication()
                self._set_config(client_configuration)
            client_configuration.refresh_api_key_hook = _refresh_api_key  # type: ignore[assignment]
        # copy these keys directly from self to configuration object
        keys = ['host', 'ssl_ca_cert', 'cert_file', 'key_file', 'verify_ssl',
                'tls_server_name', 'proxy']
        for key in keys:
            if key in self.__dict__:
                setattr(client_configuration, key, getattr(self, key))

    def load_and_set(self, client_configuration: Configuration) -> None:
        self._load_authentication()
        self._load_cluster_info()
        self._set_config(client_configuration)

    def list_contexts(self) -> list[dict[str, Any]]:
        return [context.value for context in self._config['contexts']]

    @property
    def current_context(self) -> dict[str, Any]:
        value: dict[str, Any] = self._current_context.value
        return value


class ConfigNode:
    """Remembers each config key's path and construct a relevant exception
    message in case of missing keys. The assumption is all access keys are
    present in a well-formed kube-config."""

    def __init__(self, name: str, value: Any, path: str | None = None) -> None:
        self.name = name
        self.value = value
        self.path = path

    def __contains__(self, key: Any) -> bool:
        return key in self.value

    def __len__(self) -> int:
        return len(self.value)

    def safe_get(self, key: Any) -> Any:
        if (isinstance(self.value, list) and isinstance(key, int) or
                key in self.value):
            return self.value[key]
        return None

    def __getitem__(self, key: Any) -> Any:
        v = self.safe_get(key)
        if v is None:
            raise ConfigException(
                'Invalid kube-config file. Expected key %s in %s'
                % (key, self.name))
        if isinstance(v, dict) or isinstance(v, list):
            return ConfigNode('%s/%s' % (self.name, key), v, self.path)
        else:
            return v

    @overload
    def get_with_name(self, name: str, safe: Literal[False] = False) -> ConfigNode: ...

    @overload
    def get_with_name(self, name: str, safe: Literal[True]) -> ConfigNode | None: ...

    @overload
    def get_with_name(self, name: str, safe: bool = False) -> ConfigNode | None: ...

    def get_with_name(self, name: str, safe: bool = False) -> ConfigNode | None:
        if not isinstance(self.value, list):
            raise ConfigException(
                'Invalid kube-config file. Expected %s to be a list'
                % self.name)
        result = None
        for v in self.value:
            if 'name' not in v:
                raise ConfigException(
                    'Invalid kube-config file. '
                    'Expected all values in %s list to have \'name\' key'
                    % self.name)
            if v['name'] == name:
                if result is None:
                    result = v
                else:
                    raise ConfigException(
                        'Invalid kube-config file. '
                        'Expected only one object with name %s in %s list'
                        % (name, self.name))
        if result is not None:
            if isinstance(result, ConfigNode):
                return result
            else:
                return ConfigNode(
                    '%s[name=%s]' %
                    (self.name, name), result, self.path)
        if safe:
            return None
        raise ConfigException(
            'Invalid kube-config file. '
            'Expected object with name %s in %s list' % (name, self.name))


class KubeConfigMerger:

    """Reads and merges configuration from one or more kube-config's.
    The property `config` can be passed to the KubeConfigLoader as config_dict.

    It uses a path attribute from ConfigNode to store the path to kubeconfig.
    This path is required to load certs from relative paths.

    A method `save_changes` updates changed kubeconfig's (it compares current
    state of dicts with).
    """

    def __init__(self, paths: str | IO[str] | IO[bytes]) -> None:
        self.paths: list[str] = []
        self.config_files: dict[str, dict[str, Any]] = {}
        self.config_merged: ConfigNode | dict[str, Any] | None = None
        self.config_saved: dict[str, dict[str, Any]] = {}
        if isinstance(paths, str):
            self._load_config_from_file_path(paths)
        else:
            self._load_config_from_file_like_object(paths)

    @property
    def config(self) -> ConfigNode | dict[str, Any] | None:
        return self.config_merged

    def _load_config_from_file_like_object(
            self, string: IO[str] | IO[bytes]) -> None:
        getvalue: Callable[[], str | bytes] | None = getattr(
            string, 'getvalue', None)
        if callable(getvalue):
            config = yaml.safe_load(getvalue())
        else:
            config = yaml.safe_load(string.read())

        if config is None:
            raise ConfigException(
                'Invalid kube-config.')
        if self.config_merged is None:
            self.config_merged = copy.deepcopy(config)
        # doesn't need to do any further merging

    def _load_config_from_file_path(self, string: str) -> None:
        for path in string.split(ENV_KUBECONFIG_PATH_SEPARATOR):
            if path:
                path = os.path.expanduser(path)
                if os.path.exists(path):
                    self.paths.append(path)
                    self.load_config(path)
        self.config_saved = copy.deepcopy(self.config_files)

    def load_config(self, path: str) -> None:
        with open(path, encoding='utf-8') as f:
            config = yaml.safe_load(f)

        if config is None:
            raise ConfigException(
                'Invalid kube-config. '
                '%s file is empty' % path)

        if self.config_merged is None:
            config_merged = copy.deepcopy(config)
            for item in ('clusters', 'contexts', 'users'):
                config_merged[item] = []
            self.config_merged = ConfigNode(path, config_merged, path)
        for item in ('clusters', 'contexts', 'users'):
            self._merge(item, config.get(item, []) or [], path)

        # Like kubectl, keep the current-context of the first file that sets one.
        if (config.get('current-context') and
                isinstance(self.config_merged, ConfigNode) and
                not self.config_merged.value.get('current-context')):
            self.config_merged.value['current-context'] = config['current-context']

        self.config_files[path] = config

    def _merge(self, item: str, add_cfg: list[dict[str, Any]], path: str) -> None:
        if not isinstance(self.config_merged, ConfigNode):
            return
        for new_item in add_cfg:
            for exists in self.config_merged.value[item]:
                if exists['name'] == new_item['name']:
                    break
            else:
                self.config_merged.value[item].append(ConfigNode(
                    '{}/{}'.format(path, new_item), new_item, path))

    def save_changes(self) -> None:
        for path in self.paths:
            if self.config_saved[path] != self.config_files[path]:
                self.save_config(path)
        self.config_saved = copy.deepcopy(self.config_files)

    def save_config(self, path: str) -> None:
        with open(path, 'w', encoding='utf-8') as f:
            yaml.safe_dump(self.config_files[path], f,
                           default_flow_style=False)


def _get_kube_config_loader_for_yaml_file(
        filename: str | IO[str] | IO[bytes] | None,
        persist_config: bool = False,
        **kwargs: Any) -> KubeConfigLoader:
    return _get_kube_config_loader(
        filename=filename,
        persist_config=persist_config,
        **kwargs)


def _get_kube_config_loader(
        filename: str | IO[str] | IO[bytes] | None = None,
        config_dict: ConfigNode | dict[str, Any] | None = None,
        persist_config: bool = False,
        **kwargs: Any) -> KubeConfigLoader:
    if config_dict is None:
        if filename is None:
            raise ConfigException(
                'Invalid kube-config file. '
                'No configuration found.')
        kcfg = KubeConfigMerger(filename)
        if persist_config and 'config_persister' not in kwargs:
            kwargs['config_persister'] = kcfg.save_changes

        if kcfg.config is None:
            raise ConfigException(
                'Invalid kube-config file. '
                'No configuration found.')
        return KubeConfigLoader(
            config_dict=kcfg.config,
            config_base_path=None,
            **kwargs)
    else:
        return KubeConfigLoader(
            config_dict=config_dict,
            config_base_path=None,
            **kwargs)


def list_kube_config_contexts(
        config_file: str | IO[str] | IO[bytes] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:

    if config_file is None:
        config_file = KUBE_CONFIG_DEFAULT_LOCATION

    loader = _get_kube_config_loader(filename=config_file)
    return loader.list_contexts(), loader.current_context


def load_kube_config(
        config_file: str | IO[str] | IO[bytes] | None = None,
        context: str | None = None,
        client_configuration: Configuration | None = None,
        persist_config: bool = True,
        temp_file_path: str | os.PathLike[str] | None = None) -> None:
    """Loads authentication and cluster information from kube-config file
    and stores them in kubernetes.client.configuration.

    :param config_file: Name of the kube-config file.
    :param context: set the active context. If is set to None, current_context
        from config file will be used.
    :param client_configuration: The kubernetes.client.Configuration to
        set configs to.
    :param persist_config: If True, config file will be updated when changed
        (e.g GCP token refresh).
    :param temp_file_path: store temp files path.
    """

    if config_file is None:
        config_file = KUBE_CONFIG_DEFAULT_LOCATION

    loader = _get_kube_config_loader(
        filename=config_file, active_context=context,
        persist_config=persist_config,
        temp_file_path=temp_file_path)

    if client_configuration is None:
        config = type.__call__(Configuration)
        loader.load_and_set(config)
        Configuration.set_default(config)
    else:
        loader.load_and_set(client_configuration)


def load_kube_config_from_dict(
        config_dict: dict[str, Any] | None,
        context: str | None = None,
        client_configuration: Configuration | None = None,
        persist_config: bool = True,
        temp_file_path: str | os.PathLike[str] | None = None) -> None:
    """Loads authentication and cluster information from config_dict file
    and stores them in kubernetes.client.configuration.

    :param config_dict: Takes the config file as a dict.
    :param context: set the active context. If is set to None, current_context
        from config file will be used.
    :param client_configuration: The kubernetes.client.Configuration to
        set configs to.
    :param persist_config: If True, config file will be updated when changed
        (e.g GCP token refresh).
    :param temp_file_path: store temp files path.
    """
    if config_dict is None:
        raise ConfigException(
            'Invalid kube-config dict. '
            'No configuration found.')

    loader = _get_kube_config_loader(
        config_dict=config_dict, active_context=context,
        persist_config=persist_config,
        temp_file_path=temp_file_path)

    if client_configuration is None:
        config = type.__call__(Configuration)
        loader.load_and_set(config)
        Configuration.set_default(config)
    else:
        loader.load_and_set(client_configuration)


def new_client_from_config(
        config_file: str | IO[str] | IO[bytes] | None = None,
        context: str | None = None,
        persist_config: bool = True,
        client_configuration: Configuration | None = None) -> ApiClient:
    """
    Loads configuration the same as load_kube_config but returns an ApiClient
    to be used with any API object. This will allow the caller to concurrently
    talk with multiple clusters.
    """
    if client_configuration is None:
        client_configuration = type.__call__(Configuration)
    load_kube_config(config_file=config_file, context=context,
                     client_configuration=client_configuration,
                     persist_config=persist_config)
    return ApiClient(configuration=client_configuration)


def new_client_from_config_dict(
        config_dict: dict[str, Any] | None = None,
        context: str | None = None,
        persist_config: bool = True,
        temp_file_path: str | os.PathLike[str] | None = None,
        client_configuration: Configuration | None = None) -> ApiClient:
    """
    Loads configuration the same as load_kube_config_from_dict but returns an ApiClient
    to be used with any API object. This will allow the caller to concurrently
    talk with multiple clusters.
    """
    if client_configuration is None:
        client_configuration = type.__call__(Configuration)
    load_kube_config_from_dict(config_dict=config_dict, context=context,
                               client_configuration=client_configuration,
                               persist_config=persist_config,
                               temp_file_path=temp_file_path)
    return ApiClient(configuration=client_configuration)
