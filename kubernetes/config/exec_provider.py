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

import json
import os
import subprocess
import sys
from typing import TYPE_CHECKING, Any

from .config_exception import ConfigException

if TYPE_CHECKING:
    from .kube_config import ConfigNode


class ExecProvider:
    """
    Implementation of the proposal for out-of-tree client
    authentication providers as described here --
    https://github.com/kubernetes/community/blob/master/contributors/design-proposals/auth/kubectl-exec-plugins.md

    Missing from implementation:

    * TLS cert support
    * caching
    """

    def __init__(self, exec_config: ConfigNode, cwd: str | None, cluster: ConfigNode | None = None) -> None:
        """
        exec_config must be of type ConfigNode because we depend on
        safe_get(self, key) to correctly handle optional exec provider
        config parameters.
        """
        for key in ['command', 'apiVersion']:
            if key not in exec_config:
                raise ConfigException(
                    'exec: malformed request. missing key \'%s\'' % key)
        self.api_version: str = exec_config['apiVersion']
        self.args: list[str] = [exec_config['command']]
        if exec_config.safe_get('args'):
            self.args.extend(exec_config['args'])
        self.env: dict[str, str] = os.environ.copy()
        if exec_config.safe_get('env'):
            additional_vars = {}
            for item in exec_config['env']:
                name = item['name']
                value = item['value']
                additional_vars[name] = value
            self.env.update(additional_vars)
        self.cluster: ConfigNode | None
        if exec_config.safe_get('provideClusterInfo'):
            self.cluster = cluster
        else:
            self.cluster = None
        self.cwd: str | None = cwd or None
        # client-go defaults a missing interactiveMode to IfAvailable and
        # rejects any other value it doesn't know.
        self.interactive_mode: str = (
            exec_config.safe_get('interactiveMode') or 'IfAvailable')
        if self.interactive_mode not in ('Never', 'IfAvailable', 'Always'):
            raise ConfigException(
                'exec: invalid interactiveMode %r, expected Never, '
                'IfAvailable or Always' % self.interactive_mode)
    
    @property
    def shell(self) -> bool:
        # for windows systems `shell` should be `True`
        # for other systems like linux or darwin `shell` should be `False`
        # referenes:
        # https://github.com/kubernetes-client/python/pull/2289
        # https://docs.python.org/3/library/sys.html#sys.platform
        return sys.platform in ("win32", "cygwin")

    def run(self, previous_response: dict[str, Any] | None = None) -> dict[str, Any]:
        has_terminal = hasattr(sys.stdout, 'isatty') and sys.stdout.isatty()
        # Same rules as client-go: Never keeps the plugin away from the
        # terminal, and Always fails when there is no terminal to use.
        if self.interactive_mode == 'Always' and not has_terminal:
            raise ConfigException(
                'exec: interactiveMode is Always but there is no terminal')
        is_interactive = has_terminal and self.interactive_mode != 'Never'
        kubernetes_exec_info: dict[str, Any] = {
            'apiVersion': self.api_version,
            'kind': 'ExecCredential',
            'spec': {
                'interactive': is_interactive
            }
        }
        if previous_response:
            kubernetes_exec_info['spec']['response'] = previous_response
        if self.cluster:
            kubernetes_exec_info['spec']['cluster'] = self.cluster.value
            if self.cluster.value.get("extensions"):
                for extension in self.cluster.value["extensions"]:
                    if extension["name"] == "client.authentication.k8s.io/exec":
                        kubernetes_exec_info["spec"]["cluster"]["config"] = extension["extension"]
                        break

        self.env['KUBERNETES_EXEC_INFO'] = json.dumps(kubernetes_exec_info)
        process = subprocess.Popen(
            self.args,
            stdout=subprocess.PIPE,
            stderr=sys.stderr if is_interactive else subprocess.PIPE,
            stdin=sys.stdin if is_interactive else subprocess.DEVNULL,
            cwd=self.cwd,
            env=self.env,
            universal_newlines=True,
            shell=self.shell)
        (stdout, stderr) = process.communicate()
        exit_code = process.wait()
        if exit_code != 0:
            msg = 'exec: process returned %d' % exit_code
            # stderr is not captured (None) when it goes to the terminal
            stderr = (stderr or '').strip()
            if stderr:
                msg += '. %s' % stderr
            raise ConfigException(msg)
        try:
            data = json.loads(stdout)
        except ValueError as de:
            raise ConfigException(
                'exec: failed to decode process output: %s' % de)
        for key in ('apiVersion', 'kind', 'status'):
            if key not in data:
                raise ConfigException(
                    'exec: malformed response. missing key \'%s\'' % key)
        if data['apiVersion'] != self.api_version:
            raise ConfigException(
                'exec: plugin api version %s does not match %s' %
                (data['apiVersion'], self.api_version))
        return data['status']
