# coding: utf-8


import unittest
from unittest import mock
import weakref

import kubernetes
from kubernetes.aio.client.api_client import ApiClient as AsyncApiClient
from kubernetes.aio.client.configuration import Configuration as AsyncConfiguration
from kubernetes.client.configuration import Configuration
from kubernetes.client.rest import RESTClientObject
import urllib3


class TestApiClient(unittest.TestCase):
    def test_context_manager_closes_threadpool(self):
        with kubernetes.client.ApiClient() as client:
            pool = weakref.ref(client.pool)

        self.assertIsNone(client._pool)
        self.assertIsNone(pool())

    @mock.patch('kubernetes.client.api_client.atexit.register')
    def test_atexit_closes_threadpool(self, register):
        client = kubernetes.client.ApiClient()
        client.pool

        register.assert_called_once_with(client.close)
        register.call_args.args[0]()

        self.assertIsNone(client._pool)

    def test_deserialize_dict_syntax_compatibility(self):
        client = kubernetes.client.ApiClient()

        for response_type, expected in (
            ('Dict[str, str]', {'key': 'value'}),
            ('Dict[str, Dict[str, str]]', {'outer': {'key': 'value'}}),
        ):
            with self.subTest(response_type=response_type):
                self.assertEqual(
                    client._ApiClient__deserialize(expected, response_type),
                    expected,
                )

    def test_rest_proxycare(self):

        pool = { 'proxy': urllib3.ProxyManager, 'direct': urllib3.PoolManager }

        for dst, proxy, no_proxy, expected_pool in [
             ( 'http://kube.local/',           None,                       None,                           pool['direct']),
             ( 'http://kube.local/',          'http://proxy.local:8080/',  None,                           pool['proxy']),
             ( 'http://127.0.0.1:8080/',      'http://proxy.local:8080/',  'localhost,127.0.0.0/8,.local', pool['direct']),
             ( 'http://kube.local/',          'http://proxy.local:8080/',  'localhost,127.0.0.0/8,.local', pool['direct']),
             ( 'http://kube.others.com:1234/','http://proxy.local:8080/',  'localhost,127.0.0.0/8,.local', pool['proxy']),
             ( 'http://kube.others.com:1234/','http://proxy.local:8080/',  '*',                            pool['direct']),
        ]:
            # setup input
            config = Configuration(proxy='', no_proxy='')
            setattr(config, 'host', dst)
            if proxy is not None:
                setattr(config, 'proxy', proxy)
            if no_proxy is not None:
                setattr(config, 'no_proxy', no_proxy)
            # setup done

            # test
            client = kubernetes.client.ApiClient(configuration=config)
            self.assertEqual( expected_pool, type(client.rest_client.pool_manager) )

    def test_client_go_read_retries_do_not_override_write_retries(self):
        config = Configuration(proxy='', no_proxy='', retries=urllib3.Retry(total=2))
        config.client_go_retries = True
        rest_client = RESTClientObject(config)
        rest_client.pool_manager = mock.Mock()
        rest_client.pool_manager.request.return_value = urllib3.HTTPResponse(
            body=b'{}', status=200, reason='OK',
        )

        rest_client.request(
            'PATCH',
            'http://example.test/api/v1/namespaces/default/configmaps/sample',
            headers={'Content-Type': 'application/json'},
            body={},
        )

        self.assertNotIn('retries', rest_client.pool_manager.request.call_args.kwargs)


class TestConfigurationAuthSettings(unittest.TestCase):
    """Regression tests for Configuration.auth_settings() bearer-token lookup.

    Prior to v36.0.0 the generated client stored the bearer token under
    ``api_key['authorization']`` (e.g. set by ``load_kube_config`` or by
    user code directly). v36.0.0 switched the lookup to
    ``api_key['BearerToken']`` without a fallback, which silently dropped
    the Authorization header from every outgoing request and caused 401
    Unauthorized against any cluster relying on bearer tokens.
    See: https://github.com/kubernetes-client/python/issues/2595
    """

    def _bearer_value(self, config):
        settings = config.auth_settings()
        self.assertIn('BearerToken', settings)
        return settings['BearerToken']['value']

    def test_auth_settings_with_bearer_token_key(self):
        """The new key 'BearerToken' continues to work."""
        config = Configuration()
        config.api_key['BearerToken'] = 'Bearer abc123'
        self.assertEqual(self._bearer_value(config), 'Bearer abc123')

    def test_auth_settings_with_authorization_key(self):
        """Legacy key 'authorization' is honored as a fallback."""
        config = Configuration()
        config.api_key['authorization'] = 'Bearer abc123'
        self.assertEqual(self._bearer_value(config), 'Bearer abc123')

    def test_auth_settings_bearer_token_takes_precedence(self):
        """When both keys are set, 'BearerToken' wins."""
        config = Configuration()
        config.api_key['BearerToken'] = 'Bearer new'
        config.api_key['authorization'] = 'Bearer old'
        self.assertEqual(self._bearer_value(config), 'Bearer new')

    def test_auth_settings_with_no_token(self):
        """No api_key entry yields an empty auth dict."""
        config = Configuration()
        self.assertEqual(config.auth_settings(), {})

    def test_auth_settings_with_authorization_key_and_prefix(self):
        """Legacy callers that split the token and prefix across
        api_key['authorization'] and api_key_prefix['authorization'] (rather
        than embedding "Bearer " in the token itself) must still get the
        prefix applied. https://github.com/kubernetes-client/python/issues/2592
        """
        config = Configuration()
        config.api_key['authorization'] = 'abc123'
        config.api_key_prefix['authorization'] = 'Bearer'
        self.assertEqual(self._bearer_value(config), 'Bearer abc123')


class TestAsyncConfigurationAuthSettings(unittest.IsolatedAsyncioTestCase):
    async def test_auth_settings_with_authorization_key_and_prefix(self):
        config = AsyncConfiguration()
        config.api_key['authorization'] = 'abc123'
        config.api_key_prefix['authorization'] = 'Bearer'

        self.assertEqual(
            (await config.auth_settings())['BearerToken']['value'],
            'Bearer abc123',
        )

    async def test_auth_settings_bearer_token_takes_precedence(self):
        config = AsyncConfiguration()
        config.api_key['BearerToken'] = 'Bearer new'
        config.api_key['authorization'] = 'Bearer old'

        self.assertEqual(
            (await config.auth_settings())['BearerToken']['value'],
            'Bearer new',
        )

class TestRequestTimeout(unittest.TestCase):
    def test_default_request_timeout_is_none(self):
        config = Configuration()
        self.assertIsNone(config.request_timeout)

        client = kubernetes.client.ApiClient(configuration=config)
        with mock.patch.object(client.rest_client, 'request', return_value=mock.Mock()) as req:
            client.call_api('GET', '/api/v1/pods')

        self.assertIsNone(req.call_args.kwargs['_request_timeout'])

    def test_configuration_request_timeout_used_as_default(self):
        for timeout in (10, (3, 15)):
            with self.subTest(timeout=timeout):
                config = Configuration(request_timeout=timeout)
                client = kubernetes.client.ApiClient(configuration=config)
                with mock.patch.object(
                    client.rest_client, 'request', return_value=mock.Mock()
                ) as req:
                    client.call_api('GET', '/api/v1/pods')

                self.assertEqual(req.call_args.kwargs['_request_timeout'], timeout)

    def test_explicit_request_timeout_overrides_configuration(self):
        config = Configuration(request_timeout=30)
        client = kubernetes.client.ApiClient(configuration=config)

        for explicit in (5, (1, 2), 0):
            with self.subTest(explicit=explicit):
                with mock.patch.object(
                    client.rest_client, 'request', return_value=mock.Mock()
                ) as req:
                    client.call_api(
                        'GET',
                        '/api/v1/pods',
                        _request_timeout=explicit,
                    )

                self.assertEqual(req.call_args.kwargs['_request_timeout'], explicit)

    def test_default_configuration_copy_preserves_request_timeout(self):
        prev_default = Configuration._default
        self.addCleanup(Configuration.set_default, prev_default)

        default_config = Configuration()
        default_config.request_timeout = (2, 10)
        Configuration.set_default(default_config)

        client = kubernetes.client.ApiClient()
        self.assertEqual(client.configuration.request_timeout, (2, 10))
        with mock.patch.object(client.rest_client, 'request', return_value=mock.Mock()) as req:
            client.call_api('GET', '/api/v1/pods')

        self.assertEqual(req.call_args.kwargs['_request_timeout'], (2, 10))


class TestAsyncRequestTimeout(unittest.IsolatedAsyncioTestCase):
    async def test_default_request_timeout_is_none(self):
        config = AsyncConfiguration()
        self.assertIsNone(config.request_timeout)

        client = AsyncApiClient(configuration=config)
        self.addAsyncCleanup(client.close)
        with mock.patch.object(
            client.rest_client, 'request', new=mock.AsyncMock(return_value=mock.Mock())
        ) as req:
            await client.call_api('GET', '/api/v1/pods')

        self.assertIsNone(req.call_args.kwargs['_request_timeout'])

    async def test_configuration_request_timeout_used_as_default(self):
        for timeout in (15, (2, 10)):
            with self.subTest(timeout=timeout):
                config = AsyncConfiguration(request_timeout=timeout)
                client = AsyncApiClient(configuration=config)
                self.addAsyncCleanup(client.close)
                with mock.patch.object(
                    client.rest_client, 'request', new=mock.AsyncMock(return_value=mock.Mock())
                ) as req:
                    await client.call_api('GET', '/api/v1/pods')

                self.assertEqual(req.call_args.kwargs['_request_timeout'], timeout)

    async def test_explicit_request_timeout_overrides_configuration(self):
        config = AsyncConfiguration(request_timeout=30)
        client = AsyncApiClient(configuration=config)
        self.addAsyncCleanup(client.close)

        with mock.patch.object(
            client.rest_client, 'request', new=mock.AsyncMock(return_value=mock.Mock())
        ) as req:
            await client.call_api(
                'GET',
                '/api/v1/pods',
                _request_timeout=5,
            )

        self.assertEqual(req.call_args.kwargs['_request_timeout'], 5)
