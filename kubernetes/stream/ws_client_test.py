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

import unittest
from unittest.mock import MagicMock, patch

import certifi

from . import ws_client as ws_client_module
from .ws_client import (
    get_websocket_url, WSClient, V5_CHANNEL_PROTOCOL, V4_CHANNEL_PROTOCOL,
    CLOSE_CHANNEL, STDIN_CHANNEL, STDOUT_CHANNEL, STDERR_CHANNEL,
    ERROR_CHANNEL,
)
from .ws_client import websocket_proxycare
from kubernetes.client.configuration import Configuration
from kubernetes.client.rest import ApiValueError
import os
import select
import socket
import ssl
import threading
import time
import pytest
from kubernetes import stream, client, config
import websocket

try:
    import urllib3
    urllib3.disable_warnings()
except ImportError:
    pass
@pytest.fixture(autouse=True)
def dummy_kubeconfig(tmp_path, monkeypatch):
    # Creating a kubeconfig
    content = """
        apiVersion: v1
        kind: Config
        clusters:
        - name: default
          cluster:
            server: http://127.0.0.1:8888
        contexts:
        - name: default
          context:
            cluster: default
            user: default
        users:
        - name: default
          user: {}
        current-context: default
        """
    cfg_file = tmp_path / "kubeconfig"
    cfg_file.write_text(content)
    monkeypatch.setenv("KUBECONFIG", str(cfg_file))


def dictval(dict_obj, key, default=None):
		
    return dict_obj.get(key, default)

class DummyProxy(threading.Thread):
    """
    A minimal HTTP proxy that flags any CONNECT request and returns 200 OK.
    Listens on 127.0.0.1:8888 by default.
    """
    def __init__(self, host='127.0.0.1', port=8888):
        super().__init__(daemon=True)
        self.host = host
        self.port = port
        self.received_connect = False
        self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_sock.bind((self.host, 0))
        self._server_sock.listen(1)

    def run(self):
        conn, _ = self._server_sock.accept()
        try:
            data = conn.recv(1024).decode('utf-8', errors='ignore')
            if data.startswith('CONNECT '):
                self.received_connect = True
                conn.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
        finally:
            conn.close()

class WSClientTest(unittest.TestCase):

    def test_websocket_client(self):
        for url, ws_url in [
                ('http://localhost/api', 'ws://localhost/api'),
                ('https://localhost/api', 'wss://localhost/api'),
                ('https://domain.com/api', 'wss://domain.com/api'),
                ('https://api.domain.com/api', 'wss://api.domain.com/api'),
                ('http://api.domain.com', 'ws://api.domain.com'),
                ('https://api.domain.com', 'wss://api.domain.com'),
                ('http://api.domain.com/', 'ws://api.domain.com/'),
                ('https://api.domain.com/', 'wss://api.domain.com/'),
                ]:
            self.assertEqual(get_websocket_url(url), ws_url)

    def test_websocket_proxycare(self):
        for proxy, idpass, no_proxy, expect_host, expect_port, expect_auth, expect_noproxy in [
                ( None,                             None,        None,                            None,                None, None, None ),
                ( 'http://proxy.example.com:8080/', None,        None,                            'proxy.example.com', 8080, None, None ),
                ( 'http://proxy.example.com:8080/', 'user:pass', None,                            'proxy.example.com', 8080, ('user','pass'), None),
                ( 'http://proxy.example.com:8080/', 'user:pass', '',                              'proxy.example.com', 8080, ('user','pass'), None),
                ( 'http://proxy.example.com:8080/', 'user:pass', '*',                             'proxy.example.com', 8080, ('user','pass'), ['*']),
                ( 'http://proxy.example.com:8080/', 'user:pass', '.example.com',                  'proxy.example.com', 8080, ('user','pass'), ['.example.com']),
                ( 'http://proxy.example.com:8080/', 'user:pass', 'localhost,.local,.example.com',  'proxy.example.com', 8080, ('user','pass'), ['localhost','.local','.example.com']),
                ( 'http://proxy.example.com:8080/', 'user:pa:ss:word', None,                       'proxy.example.com', 8080, ('user','pa:ss:word'), None),
                ]:
            #  input setup
            cfg = Configuration(proxy='', no_proxy='')
            if proxy:
                cfg.proxy = proxy
            if idpass:
                cfg.proxy_headers = urllib3.util.make_headers(proxy_basic_auth=idpass)
            if no_proxy is not None:
                cfg.no_proxy = no_proxy
						
						 
            connect_opts = websocket_proxycare({}, cfg, None, None)
            assert dictval(connect_opts, 'http_proxy_host') == expect_host
            assert dictval(connect_opts, 'http_proxy_port') == expect_port
            assert dictval(connect_opts, 'http_proxy_auth') == expect_auth
            assert dictval(connect_opts, 'http_no_proxy') == expect_noproxy

    def test_websocket_proxycare_invalid_basic_credentials(self):
        for proxy_auth in [
                urllib3.util.make_headers(proxy_basic_auth='useronly')['proxy-authorization'],
                'Basic',
                ]:
            cfg = Configuration(proxy='http://proxy.example.com:8080/', no_proxy='')
            cfg.proxy_headers = {'proxy-authorization': proxy_auth}
            with self.assertRaises(ApiValueError):
                websocket_proxycare({}, cfg, None, None)


class WSClientMultiFrameReadTest(unittest.TestCase):
    """Tests that reads spanning multiple websocket frames are not
    truncated at a frame boundary (issue #2226)"""

    def setUp(self):
        # Mock configuration to avoid real connections in WSClient.__init__
        self.config_mock = MagicMock()
        self.config_mock.assert_hostname = False
        self.config_mock.api_key = {}
        self.config_mock.proxy = None
        self.config_mock.ssl_ca_cert = None
        self.config_mock.cert_file = None
        self.config_mock.key_file = None
        self.config_mock.verify_ssl = True

    def _make_client(self, mock_ws):
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_create.return_value = mock_ws
            return WSClient(self.config_mock, "wss://test", headers=None,
                            capture_all=True)

    def test_read_stdout_returns_all_available_frames(self):
        """Verify a single peek/read returns output spanning several frames.

        The server sends long exec stdout as a sequence of websocket
        messages (32768 bytes each). Reading only one frame per update()
        truncated the output at a frame boundary for callers using the
        peek_stdout()/read_stdout() pattern."""
        frame_payload = 32768
        total = 70000
        payload = b'x' * total

        mock_ws = MagicMock()
        mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
        mock_ws.connected = True
        client = self._make_client(mock_ws)

        server_sock, client_sock = socket.socketpair()
        try:
            # Make sure the whole simulated server output fits in the
            # socket buffers so sendall() below cannot block.
            client_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF,
                                   4 * frame_payload)
            server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF,
                                   4 * frame_payload)

            ws = websocket.WebSocket()
            ws.sock = client_sock
            ws.connected = True
            client.sock = ws

            # The stdout messages (server frames are unmasked), followed by
            # a close frame, just like an exec of `cat <long file>`.
            frames = b''
            for offset in range(0, total, frame_payload):
                chunk = (bytes([STDOUT_CHANNEL])
                         + payload[offset:offset + frame_payload])
                frames += websocket.ABNF(
                    1, 0, 0, 0, websocket.ABNF.OPCODE_BINARY, 0,
                    chunk).format()
            frames += websocket.ABNF(
                1, 0, 0, 0, websocket.ABNF.OPCODE_CLOSE, 0,
                b'\x03\xe8').format()
            server_sock.sendall(frames)

            out = ''
            if client.peek_stdout(timeout=5):
                out = client.read_stdout()

            self.assertEqual(len(out), total)
            # The close frame was consumed as well
            self.assertFalse(client.is_open())
        finally:
            server_sock.close()
            client_sock.close()

    def test_update_consumes_all_immediately_available_frames(self):
        """Verify update() drains every frame that is already readable"""
        with patch('select.POLLIN', 1, create=True), \
             patch('select.poll', create=True) as mock_poll, \
             patch('select.select') as mock_select:
            # The socket reports readable twice, then has no more data.
            mock_poll.return_value.poll.side_effect = [
                [(10, select.POLLIN)], [(10, select.POLLIN)], []]
            mock_select.side_effect = [
                ([10], [], []), ([10], [], []), ([], [], [])]

            frame1 = MagicMock()
            frame1.data = bytes([STDOUT_CHANNEL]) + b'first'
            frame2 = MagicMock()
            frame2.data = bytes([STDOUT_CHANNEL]) + b'second'

            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_ws.recv_data_frame.side_effect = [
                (websocket.ABNF.OPCODE_BINARY, frame1),
                (websocket.ABNF.OPCODE_BINARY, frame2)]

            client = self._make_client(mock_ws)
            client.update(timeout=0)

            self.assertEqual(mock_ws.recv_data_frame.call_count, 2)
            self.assertEqual(client._channels.get(STDOUT_CHANNEL),
                             'firstsecond')

    def test_update_drains_frames_already_decrypted_by_tls(self):
        """Verify update() drains frames a TLS socket already decrypted.

        An SSL socket decrypts a whole record at a time, so the frames after
        the first one can sit in the TLS buffer with nothing left on the raw
        socket for poll() to report. Reading only the first of them truncated
        the output of a single update() on an https connection."""

        class FakeSSLSocket:
            def __init__(self):
                self.pending_calls = 0

            def pending(self):
                # The second frame is already decrypted and waiting.
                self.pending_calls += 1
                return 1 if self.pending_calls <= 2 else 0

            def fileno(self):
                return 10

        with patch.object(ssl, 'SSLSocket', FakeSSLSocket), \
                patch('select.POLLIN', 1, create=True), \
                patch('select.poll', create=True) as mock_poll, \
                patch('select.select') as mock_select:
            # The raw socket never reports readable: the bytes are in the
            # TLS layer, not in the kernel buffer.
            mock_poll.return_value.poll.return_value = []
            mock_select.return_value = ([], [], [])

            frame1 = MagicMock()
            frame1.data = bytes([STDOUT_CHANNEL]) + b'first'
            frame2 = MagicMock()
            frame2.data = bytes([STDOUT_CHANNEL]) + b'second'

            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_ws.sock = FakeSSLSocket()
            mock_ws.recv_data_frame.side_effect = [
                (websocket.ABNF.OPCODE_BINARY, frame1),
                (websocket.ABNF.OPCODE_BINARY, frame2)]

            client = self._make_client(mock_ws)
            client.update(timeout=0)

            self.assertEqual(mock_ws.recv_data_frame.call_count, 2)
            self.assertEqual(client._channels.get(STDOUT_CHANNEL),
                             'firstsecond')

    def test_update_stops_draining_on_close_frame(self):
        """Verify the drain loop terminates when a close frame arrives"""
        with patch('select.POLLIN', 1, create=True), \
             patch('select.poll', create=True) as mock_poll, \
             patch('select.select') as mock_select:
            # The socket always reports readable.
            mock_poll.return_value.poll.return_value = [(10, select.POLLIN)]
            mock_select.return_value = ([10], [], [])

            frame1 = MagicMock()
            frame1.data = bytes([STDOUT_CHANNEL]) + b'output'
            close_frame = MagicMock()
            close_frame.data = b'\x03\xe8'

            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_ws.recv_data_frame.side_effect = [
                (websocket.ABNF.OPCODE_BINARY, frame1),
                (websocket.ABNF.OPCODE_CLOSE, close_frame)]

            client = self._make_client(mock_ws)
            client.update(timeout=0)

            self.assertEqual(mock_ws.recv_data_frame.call_count, 2)
            self.assertEqual(client._channels.get(STDOUT_CHANNEL), 'output')
            self.assertFalse(client.is_open())


class WSClientProtocolTest(unittest.TestCase):
    """Tests for WSClient V5 protocol handling"""

    def setUp(self):
        # Mock configuration to avoid real connections in WSClient.__init__
        self.config_mock = MagicMock()
        self.config_mock.assert_hostname = False
        self.config_mock.api_key = {}
        self.config_mock.proxy = None
        self.config_mock.ssl_ca_cert = None
        self.config_mock.cert_file = None
        self.config_mock.key_file = None
        self.config_mock.verify_ssl = True

    def test_create_websocket_header(self):
        """Verify sec-websocket-protocol header requests v5 first"""
        # Patch WebSocket class in the module
        with patch.object(ws_client_module, 'WebSocket', autospec=True) as mock_ws_cls:
            mock_ws = mock_ws_cls.return_value

            WSClient(self.config_mock, "ws://test", headers=None, capture_all=True)

            mock_ws.connect.assert_called_once()
            call_args = mock_ws.connect.call_args
            # connect(url, **options)
            # check kwargs for 'header'
            kwargs = call_args[1]
            self.assertIn('header', kwargs)
            expected_header = f"sec-websocket-protocol: {V5_CHANNEL_PROTOCOL},{V4_CHANNEL_PROTOCOL}"
            self.assertIn(expected_header, kwargs['header'])

    def test_create_websocket_header_case_insensitive(self):
        """Verify Authorization and Sec-WebSocket-Protocol headers with custom casing are preserved."""
        with patch.object(ws_client_module, 'WebSocket', autospec=True) as mock_ws_cls:
            mock_ws = mock_ws_cls.return_value

            headers = {
                'Authorization': 'Bearer test-bearer-token',
                'Sec-WebSocket-Protocol': 'v5.channel.k8s.io'
            }
            ws_client_module.create_websocket(
                self.config_mock, "ws://test", headers=headers
            )

            mock_ws.connect.assert_called_once()
            call_args = mock_ws.connect.call_args
            kwargs = call_args[1]
            self.assertIn('header', kwargs)
            self.assertIn('authorization: Bearer test-bearer-token', kwargs['header'])
            self.assertIn('sec-websocket-protocol: v5.channel.k8s.io', kwargs['header'])

    def test_create_websocket_uppercase_authorization_header(self):
        """Verify all-caps AUTHORIZATION header is recognized."""
        with patch.object(ws_client_module, 'WebSocket', autospec=True) as mock_ws_cls:
            mock_ws = mock_ws_cls.return_value

            headers = {
                'AUTHORIZATION': 'Basic dXNlcjpwYXNz'
            }
            ws_client_module.create_websocket(
                self.config_mock, "ws://test", headers=headers
            )

            mock_ws.connect.assert_called_once()
            kwargs = mock_ws.connect.call_args[1]
            self.assertIn('authorization: Basic dXNlcjpwYXNz', kwargs['header'])
            expected_proto = f"sec-websocket-protocol: {V5_CHANNEL_PROTOCOL},{V4_CHANNEL_PROTOCOL}"
            self.assertIn(expected_proto, kwargs['header'])

    def test_websocket_proxycare_case_insensitive(self):
        """Verify proxy-authorization header casing in proxy_headers is handled."""
        config = Configuration()
        config.proxy = "http://proxy.example.com:8080"
        config.proxy_headers = {
            'Proxy-Authorization': 'Basic dXNlcjpwYXNzd29yZA=='
        }
        connect_opt = {}
        result = websocket_proxycare(connect_opt, config, "ws://test", headers=None)
        self.assertIn('http_proxy_auth', result)
        self.assertEqual(result['http_proxy_auth'], ('user', 'password'))

    def test_create_websocket_tuple_timeout(self):
        """Verify _request_timeout tuple sets connect timeout and
        resets socket timeout to read timeout."""
        with patch.object(
            ws_client_module, 'WebSocket', autospec=True
        ) as mock_ws_cls:
            mock_ws = mock_ws_cls.return_value
            ws_client_module.create_websocket(
                self.config_mock, "ws://test", headers=None,
                _request_timeout=(5, 10))
            mock_ws.connect.assert_called_once()
            kwargs = mock_ws.connect.call_args[1]
            self.assertEqual(kwargs.get('timeout'), 5)
            mock_ws.settimeout.assert_called_once_with(10)

    def test_create_websocket_tuple_timeout_none_read(self):
        """Verify (connect, None) tuple resets socket timeout to None
        post-handshake."""
        with patch.object(
            ws_client_module, 'WebSocket', autospec=True
        ) as mock_ws_cls:
            mock_ws = mock_ws_cls.return_value
            ws_client_module.create_websocket(
                self.config_mock, "ws://test", headers=None,
                _request_timeout=(5, None))
            mock_ws.connect.assert_called_once()
            kwargs = mock_ws.connect.call_args[1]
            self.assertEqual(kwargs.get('timeout'), 5)
            mock_ws.settimeout.assert_called_once_with(None)

    def test_create_websocket_scalar_timeout(self):
        """Verify scalar _request_timeout sets connect timeout and resets
        socket timeout."""
        with patch.object(
            ws_client_module, 'WebSocket', autospec=True
        ) as mock_ws_cls:
            mock_ws = mock_ws_cls.return_value
            ws_client_module.create_websocket(
                self.config_mock, "ws://test", headers=None,
                _request_timeout=15)
            mock_ws.connect.assert_called_once()
            kwargs = mock_ws.connect.call_args[1]
            self.assertEqual(kwargs.get('timeout'), 15)
            mock_ws.settimeout.assert_called_once_with(15)

    def test_create_websocket_no_timeout(self):
        """Verify omitting _request_timeout does not call settimeout."""
        with patch.object(
            ws_client_module, 'WebSocket', autospec=True
        ) as mock_ws_cls:
            mock_ws = mock_ws_cls.return_value
            ws_client_module.create_websocket(
                self.config_mock, "ws://test", headers=None)
            mock_ws.connect.assert_called_once()
            kwargs = mock_ws.connect.call_args[1]
            self.assertNotIn('timeout', kwargs)
            mock_ws.settimeout.assert_not_called()

    def test_run_forever_tuple_timeout(self):
        """Verify run_forever unrolls (connect, read) tuple and uses read
        timeout."""
        with patch.object(ws_client_module, 'create_websocket'):
            client = ws_client_module.WSClient(
                self.config_mock, "ws://test", headers=None,
                capture_all=True)
            with patch.object(client, 'is_open', side_effect=[True, False]), \
                 patch.object(client, 'update') as mock_update:
                client.run_forever(timeout=(1, 10))
                mock_update.assert_called_once()
                called_timeout = mock_update.call_args[1]['timeout']
                self.assertIsInstance(called_timeout, float)
                self.assertTrue(5 < called_timeout <= 10)

    def test_run_forever_tuple_timeout_none_read(self):
        """Verify run_forever handles (connect, None) tuple timeout"""
        with patch.object(ws_client_module, 'create_websocket'):
            client = ws_client_module.WSClient(
                self.config_mock, "ws://test", headers=None,
                capture_all=True)
            with patch.object(client, 'is_open', side_effect=[True, False]), \
                 patch.object(client, 'update') as mock_update:
                client.run_forever(timeout=(5, None))
                mock_update.assert_called_once_with(timeout=None)

    def test_websocket_call_reuses_captured_output(self):
        for output in ("hello 🌍", b"\x00\xff"):
            with self.subTest(output=output), \
                    patch.object(ws_client_module, 'WSClient') as client:
                client.return_value.read_all.return_value = output
                response = ws_client_module.websocket_call(
                    self.config_mock, 'GET', 'http://test/exec',
                    binary=isinstance(output, bytes))
                self.assertIs(response.data, output)
                self.assertEqual(response.status, 200)

    def test_websocket_call_passes_tuple_request_timeout(self):
        """Verify websocket_call forwards tuple _request_timeout"""
        with patch.object(ws_client_module, 'WSClient') as mock_client_cls:
            mock_client = mock_client_cls.return_value
            mock_client.read_all.return_value = "output"
            ws_client_module.websocket_call(
                self.config_mock, 'GET', 'http://test/exec',
                _request_timeout=(5, 10))
            mock_client_cls.assert_called_once()
            self.assertEqual(
                mock_client_cls.call_args[1].get('_request_timeout'), (5, 10))
            mock_client.run_forever.assert_called_once_with(timeout=(5, 10))

    def test_portforward_call_passes_request_timeout(self):
        """Verify portforward_call forwards _request_timeout"""
        with patch.object(ws_client_module, 'create_websocket') as mock_c, \
             patch.object(ws_client_module, 'PortForward') as mock_pf:
            mock_ws = mock_c.return_value
            mock_pf.return_value = 'mock_portforward'
            res = ws_client_module.portforward_call(
                self.config_mock,
                'GET',
                'http://test/portforward',
                query_params=[('ports', '8080')],
                _request_timeout=(5, 10),
            )
            self.assertEqual(res, 'mock_portforward')
            mock_c.assert_called_once_with(
                self.config_mock,
                'ws://test/portforward?ports=8080',
                None,
                _request_timeout=(5, 10),
            )
            mock_pf.assert_called_once_with(mock_ws, [8080])

    def test_close_channel_v5(self):
        """Verify close_channel sends correct frame when v5 is negotiated"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_create.return_value = mock_ws

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True)
            client.close_channel(0)

            mock_ws.send.assert_called_with(bytes([CLOSE_CHANNEL, STDIN_CHANNEL]), opcode=websocket.ABNF.OPCODE_BINARY)

    def test_close_channel_v4(self):
        """Verify close_channel does nothing when v4 is negotiated"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_ws = MagicMock()
            mock_ws.subprotocol = V4_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_create.return_value = mock_ws

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True)
            client.close_channel(0)

            mock_ws.send.assert_not_called()

    def test_update_receives_close_v5(self):
        """Verify update processes close signal when v5 is negotiated"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create, \
            patch('select.select') as mock_select:

            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_ws.sock.fileno.return_value = 10

            # Setup frame with close signal for channel 0
            frame = MagicMock()
            frame.data = bytes([CLOSE_CHANNEL, STDIN_CHANNEL])
            mock_ws.recv_data_frame.return_value = (websocket.ABNF.OPCODE_BINARY, frame)

            mock_create.return_value = mock_ws
            # Make select return ready
            mock_select.return_value = ([mock_ws.sock], [], [])

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True)
            client.update(timeout=0)

            self.assertIn(0, client._closed_channels)

    def test_update_ignores_close_signal_v4(self):
        """Verify update treats 0xFF as regular data (or ignores signal interpretation) when v4"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create, \
            patch('select.POLLIN', 1, create=True), \
            patch('select.poll', create=True) as mock_poll, \
            patch('select.select') as mock_select:

            mock_ws = MagicMock()
            mock_ws.subprotocol = V4_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_ws.sock.fileno.return_value = 10

            # Setup frame that looks like close signal but should be treated as data
            frame = MagicMock()
            frame.data = bytes([CLOSE_CHANNEL, STDIN_CHANNEL])
            mock_ws.recv_data_frame.return_value = (websocket.ABNF.OPCODE_BINARY, frame)

            mock_create.return_value = mock_ws
            # The frame is readable once, then there is no more data.
            mock_poll.return_value.poll.side_effect = [
                [(10, select.POLLIN)], []]
            mock_select.side_effect = [
                ([mock_ws.sock], [], []), ([], [], [])]

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True, binary=True) # binary=True to avoid decode errors
            client.update(timeout=0)

            # Should NOT be in closed channels
            self.assertNotIn(0, client._closed_channels)
            # Should be in data channels (channel 255 with data \x00)
            # Code: channel = data[0] (255), data = data[1:] (\x00)
            # if channel (255) not in _channels...
            self.assertIn(255, client._channels)
            self.assertEqual(client._channels[255], b'\x00')

    def test_readline_channel_closed_with_leftover_data(self):
        """Verify readline_channel flushes remaining buffer when channel is closed"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_create.return_value = mock_ws

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True, binary=False)

            # Simulate some data in the channel buffer, and then close it
            client._channels[1] = "hello"
            client._closed_channels.add(1)

            # First call to readline should flush "hello" even though there is no newline
            line1 = client.readline_channel(1)
            self.assertEqual(line1, "hello")

            # Subsequent call should return empty string
            line2 = client.readline_channel(1)
            self.assertEqual(line2, "")

    def test_readline_channel_closed_with_leftover_data_binary(self):
        """Verify readline_channel flushes remaining buffer when channel is closed in binary mode"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_create.return_value = mock_ws

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True, binary=True)

            # Simulate some bytes in the channel buffer, and then close it
            client._channels[1] = b"hello-binary"
            client._closed_channels.add(1)

            # First call to readline should flush leftover bytes
            line1 = client.readline_channel(1)
            self.assertEqual(line1, b"hello-binary")

            # Subsequent call should return empty bytes
            line2 = client.readline_channel(1)
            self.assertEqual(line2, b"")

    def test_readline_channel_returns_lines_received_with_the_close(self):
        """Verify lines that arrive together with the connection close are
        returned once each, and so is a last line without a newline."""
        for binary, lines in (
                (False, ["a", "b", "end", ""]),
                (True, [b"a", b"b", b"end", b""])):
            with self.subTest(binary=binary):
                server_sock, client_sock = socket.socketpair()
                with server_sock, client_sock:
                    ws = websocket.WebSocket()
                    ws.sock = client_sock
                    ws.connected = True
                    with patch.object(ws_client_module, 'create_websocket', return_value=ws):
                        client = WSClient(self.config_mock, "wss://test", headers=None, capture_all=True, binary=binary)
                    output = websocket.ABNF(
                        1, 0, 0, 0, websocket.ABNF.OPCODE_BINARY, 0, bytes([STDOUT_CHANNEL]) + b"a\nb\nend")
                    close = websocket.ABNF(
                        1, 0, 0, 0, websocket.ABNF.OPCODE_CLOSE, 0, b"\x03\xe8")
                    server_sock.sendall(output.format() + close.format())

                    self.assertEqual([client.readline_stdout(timeout=5) for _ in lines], lines)
                    self.assertFalse(client.is_open())

    def test_read_channel_closed_with_leftover_data(self):
        """Verify read_channel drains leftover data and then short-circuits on closed channel"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_ws.sock.fileno.return_value = 10
            mock_create.return_value = mock_ws

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True, binary=False)

            # Simulate leftover data and closed channel
            client._channels[1] = "hello"
            client._closed_channels.add(1)

            # First call should drain data
            data1 = client.read_channel(1)
            self.assertEqual(data1, "hello")

            # Subsequent call should short-circuit and return empty string
            # Patch `update` to assert it is NOT called (short-circuit)
            with patch.object(client, 'update') as mock_update:
                data2 = client.read_channel(1)
                self.assertEqual(data2, "")
                mock_update.assert_not_called()

    def test_peek_channel_closed_with_leftover_data(self):
        """Verify peek_channel allows peeking leftover data and then short-circuits after draining"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create, \
             patch('select.POLLIN', 1, create=True), \
             patch('select.poll', create=True) as mock_poll:
            mock_poll.return_value.poll.return_value = []
            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_ws.sock.fileno.return_value = 10
            mock_create.return_value = mock_ws

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True, binary=False)

            # Simulate leftover data and closed channel
            client._channels[1] = "hello"
            client._closed_channels.add(1)

            # First peek should return data without draining
            data1 = client.peek_channel(1)
            self.assertEqual(data1, "hello")

            # Second peek should still return data
            data2 = client.peek_channel(1)
            self.assertEqual(data2, "hello")

            # Drain it
            client.read_channel(1)

            # Now peek should short-circuit and return empty string
            # Patch `update` to assert it is NOT called (short-circuit)
            with patch.object(client, 'update') as mock_update:
                data3 = client.peek_channel(1)
                self.assertEqual(data3, "")
                mock_update.assert_not_called()

    def test_update_infinite_timeout_polls_without_overflow(self):
        """Verify update maps an infinite (default) timeout to a blocking poll instead of overflowing"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create, \
             patch('select.POLLIN', 1, create=True), \
             patch('select.poll', create=True) as mock_poll:
            mock_poll.return_value.poll.return_value = []
            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_ws.sock.fileno.return_value = 10
            mock_create.return_value = mock_ws

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True)
            client.update(timeout=float("inf"))

            mock_poll.return_value.poll.assert_called_once_with(None)

    def test_update_infinite_timeout_without_poll(self):
        with patch.object(ws_client_module, 'create_websocket') as mock_create, \
             patch.object(ws_client_module, 'select', spec=['select']) as mock_select:
            mock_ws = MagicMock()
            mock_ws.connected = True
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_create.return_value = mock_ws
            mock_select.select.return_value = ([], [], [])

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True)
            client.update(timeout=float("inf"))

            mock_select.select.assert_called_once_with((mock_ws.sock,), (), (), None)
            mock_ws.recv_data_frame.assert_not_called()

    def test_readline_channel_returns_empty_string_on_expired_timeout(self):
        """Verify readline_channel returns '' (not None) when a finite timeout expires"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_create.return_value = mock_ws

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True, binary=False)
            with patch.object(client, 'update'):
                line = client.readline_channel(1, timeout=0.01)
            self.assertEqual(line, "")

    def test_readline_channel_returns_empty_bytes_on_expired_timeout(self):
        """Verify readline_channel returns b'' (not None) when a finite timeout expires in binary mode"""
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_create.return_value = mock_ws

            client = WSClient(self.config_mock, "ws://test", headers=None, capture_all=True, binary=True)
            with patch.object(client, 'update'):
                line = client.readline_channel(1, timeout=0.01)
            self.assertEqual(line, b"")


class WSClientUpdateTest(unittest.TestCase):
    """Tests for WSClient.update() frame consumption (issue #2375)"""

    def setUp(self):
        # Mock configuration to avoid real connections in WSClient.__init__
        self.config_mock = MagicMock()
        self.config_mock.assert_hostname = False
        self.config_mock.api_key = {}
        self.config_mock.proxy = None
        self.config_mock.ssl_ca_cert = None
        self.config_mock.cert_file = None
        self.config_mock.key_file = None
        self.config_mock.verify_ssl = True

    def _make_client(self, mock_ws):
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_create.return_value = mock_ws
            return WSClient(self.config_mock, "wss://test", headers=None,
                            capture_all=True, binary=True)

    def test_update_reads_frames_pending_in_ssl_buffer(self):
        """Verify update reads a frame buffered inside the SSL socket even
        when the underlying socket does not report as readable.

        SSL sockets decrypt a whole TLS record at a time, so frames that
        share a TLS record with a previously read frame sit decrypted in
        the SSLSocket's buffer where select()/poll() cannot see them."""
        with patch('select.POLLIN', 1, create=True), \
             patch('select.poll', create=True) as mock_poll, \
             patch('select.select') as mock_select:
            # Nothing is readable on the underlying socket.
            mock_poll.return_value.poll.return_value = []
            mock_select.return_value = ([], [], [])

            mock_ws = MagicMock()
            mock_ws.subprotocol = V4_CHANNEL_PROTOCOL
            mock_ws.connected = True
            # A decrypted frame is waiting inside the SSL socket. pending()
            # drains to 0 once that frame has been read, so the loop in
            # update() ends instead of finding the same frame forever.
            mock_ws.sock = MagicMock(spec=ssl.SSLSocket)
            pending = iter([6, 0])
            mock_ws.sock.pending.side_effect = lambda: next(pending, 0)
            frame = MagicMock()
            frame.data = bytes([STDOUT_CHANNEL]) + b'hello'
            mock_ws.recv_data_frame.return_value = (websocket.ABNF.OPCODE_BINARY, frame)

            client = self._make_client(mock_ws)
            client.update(timeout=0)

            self.assertEqual(client._channels.get(STDOUT_CHANNEL), b'hello')

    def test_update_polls_when_no_ssl_data_pending(self):
        """Verify update falls back to poll/select when the SSL socket has no
        buffered data"""
        with patch('select.POLLIN', 1, create=True), \
             patch('select.poll', create=True) as mock_poll, \
             patch('select.select') as mock_select:
            mock_poll.return_value.poll.return_value = []
            mock_select.return_value = ([], [], [])

            mock_ws = MagicMock()
            mock_ws.subprotocol = V4_CHANNEL_PROTOCOL
            mock_ws.connected = True
            mock_ws.sock = MagicMock(spec=ssl.SSLSocket)
            mock_ws.sock.pending.return_value = 0

            client = self._make_client(mock_ws)
            client.update(timeout=0)

            mock_ws.recv_data_frame.assert_not_called()

    def test_update_receives_fragmented_message(self):
        """Verify a message fragmented into continuation frames is delivered
        in full.

        websocket-client reassembles continuation (OPCODE_CONT) frames inside
        recv_data_frame() and returns the opcode of the initial frame, so
        update() must buffer the complete message."""
        mock_ws = MagicMock()
        mock_ws.subprotocol = V4_CHANNEL_PROTOCOL
        mock_ws.connected = True
        client = self._make_client(mock_ws)

        server_sock, client_sock = socket.socketpair()
        try:
            ws = websocket.WebSocket()
            ws.sock = client_sock
            ws.connected = True
            client.sock = ws

            # A stdout message fragmented into an initial data frame (fin=0)
            # and a continuation frame (fin=1); server frames are unmasked.
            initial = websocket.ABNF(0, 0, 0, 0, websocket.ABNF.OPCODE_BINARY,
                                     0, bytes([STDOUT_CHANNEL]) + b'A' * 10)
            cont = websocket.ABNF(1, 0, 0, 0, websocket.ABNF.OPCODE_CONT,
                                  0, b'B' * 10)
            server_sock.sendall(initial.format() + cont.format())

            client.update(timeout=5)

            self.assertEqual(client._channels.get(STDOUT_CHANNEL),
                             b'A' * 10 + b'B' * 10)
        finally:
            server_sock.close()
            client_sock.close()

    def _update_with_frames(self, subprotocol, frames):
        """Return a text mode client that has received the given frames."""
        mock_ws = MagicMock()
        mock_ws.subprotocol = subprotocol
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_create.return_value = mock_ws
            client = WSClient(self.config_mock, "wss://test", headers=None,
                              capture_all=True)

        server_sock, client_sock = socket.socketpair()
        try:
            ws = websocket.WebSocket()
            ws.sock = client_sock
            ws.connected = True
            client.sock = ws
            for opcode, data in frames:
                server_sock.sendall(
                    websocket.ABNF(1, 0, 0, 0, opcode, 0, data).format())
            client.update(timeout=5)
        finally:
            server_sock.close()
            client_sock.close()
        return client

    def test_update_decodes_character_split_across_frames(self):
        """Verify a multi-byte character cut by a frame boundary is decoded,
        also when a frame of another channel arrives in between."""
        out, err = 'é€'.encode(), '日'.encode()
        client = self._update_with_frames(V4_CHANNEL_PROTOCOL, [
            (websocket.ABNF.OPCODE_BINARY, bytes([STDOUT_CHANNEL]) + out[:3]),
            (websocket.ABNF.OPCODE_BINARY, bytes([STDERR_CHANNEL]) + err[:1]),
            (websocket.ABNF.OPCODE_BINARY, bytes([STDOUT_CHANNEL]) + out[3:]),
            (websocket.ABNF.OPCODE_BINARY, bytes([STDERR_CHANNEL]) + err[1:]),
        ])

        self.assertEqual(client._channels, {STDOUT_CHANNEL: 'é€', STDERR_CHANNEL: '日'})
        self.assertEqual(client.read_all(), 'é€日')

    def test_update_replaces_character_cut_off_by_close(self):
        """Verify output that ends in the middle of a character keeps a
        replacement character. A connection close ends every channel, a v5
        close only the channel it names."""
        frames = [
            (websocket.ABNF.OPCODE_BINARY, bytes([STDOUT_CHANNEL]) + b'ok\xe2\x82'),
            (websocket.ABNF.OPCODE_BINARY, bytes([STDERR_CHANNEL]) + b'\xe6'),
        ]
        for subprotocol, close, expected in (
                (V4_CHANNEL_PROTOCOL,
                 (websocket.ABNF.OPCODE_CLOSE, b'\x03\xe8'),
                 {STDOUT_CHANNEL: 'ok\ufffd', STDERR_CHANNEL: '\ufffd'}),
                (V5_CHANNEL_PROTOCOL,
                 (websocket.ABNF.OPCODE_BINARY, bytes([CLOSE_CHANNEL, STDOUT_CHANNEL])),
                 {STDOUT_CHANNEL: 'ok\ufffd'})):
            with self.subTest(subprotocol=subprotocol):
                client = self._update_with_frames(subprotocol, frames + [close])

                self.assertEqual(client._channels, expected)
                self.assertEqual(client.read_all(), ''.join(expected.values()))


@pytest.fixture(scope="module")
def dummy_proxy():
    #Dummy Proxy
    proxy = DummyProxy(port=8888)
    proxy.start()
    yield proxy

@pytest.fixture(autouse=True)
def clear_proxy_env(monkeypatch):
    for var in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy"):
        monkeypatch.delenv(var, raising=False)

def apply_proxy_to_conf():
    #apply HTTPS_PROXY env var and set it as global.   
    cfg = client.Configuration.get_default_copy()
    cfg.proxy = os.getenv("HTTPS_PROXY")
    cfg.no_proxy = os.getenv("NO_PROXY", "")
    client.Configuration.set_default(cfg)

def test_rest_call_ignores_env(dummy_proxy, monkeypatch):
    # HTTPS_PROXY to dummy proxy
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:8888")
    # Avoid real HTTP request
    monkeypatch.setattr(client.CoreV1Api, "list_namespace", lambda self, *_args, **_kwargs: None)
    # Load config using kubeconfig
    config.load_kube_config(config_file=os.environ["KUBECONFIG"])
    apply_proxy_to_conf()
    # HTTPS_PROXY to dummy proxy
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:8888")
    config.load_kube_config(config_file=os.environ["KUBECONFIG"])
    apply_proxy_to_conf()
    v1 = client.CoreV1Api()
    v1.list_namespace(_preload_content=False)
    assert not dummy_proxy.received_connect, "REST path should ignore HTTPS_PROXY"

def test_websocket_call_honors_env(dummy_proxy, monkeypatch):
    # set HTTPS_PROXY again
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:8888")
    # Load kubeconfig
    config.load_kube_config(config_file=os.environ["KUBECONFIG"])
    apply_proxy_to_conf()
    opts = websocket_proxycare({}, client.Configuration.get_default_copy(), None, None)
    assert opts.get('http_proxy_host') == '127.0.0.1'
    assert opts.get('http_proxy_port') == 8888
    # Optionally verify no_proxy parsing
    assert opts.get('http_no_proxy') is None


TEST_CA_PEM = """-----BEGIN CERTIFICATE-----
MIIBkDCCATWgAwIBAgIUBhjtqf+Sq0WeQ4JEcMTaXGZmd1swCgYIKoZIzj0EAwIw
HDEaMBgGA1UEAwwRd3MtY2xpZW50LXRlc3QtY2EwIBcNMjYxMTE4MDIyNzAwWhgP
MjEyNjEwMjUwMjI3MDBaMBwxGjAYBgNVBAMMEXdzLWNsaWVudC10ZXN0LWNhMFkw
EwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEiTDv6Yk7OqV4dT7KlOEHhG0fmiwdgG1E
IDATkDILQy0je0GkQBmJ2AUwKWEEHlNKypdkKN08/ApfQ7xIN5L3QKNTMFEwHQYD
VR0OBBYEFHMnE6d3WtsviVtqctHfpvDNUYkGMB8GA1UdIwQYMBaAFHMnE6d3Wtsv
iVtqctHfpvDNUYkGMA8GA1UdEwEB/wQFMAMBAf8wCgYIKoZIzj0EAwIDSQAwRgIh
ANGLLfyfwq5CYkujsECHs0wOpIYNV40HVlNhxIPAO6rgAiEA9BQQFDAoqm2SmjvK
TtGlcOfZux0zojBk7MLlXSZpN6g=
-----END CERTIFICATE-----
"""


class CreateWebsocketCaCertDataTest(unittest.TestCase):

    def _sslopt(self, configuration, url="wss://example.com"):
        with patch.object(ws_client_module, 'WebSocket', autospec=True) as mock_ws_cls:
            ws_client_module.create_websocket(configuration, url)
        return mock_ws_cls.call_args[1]['sslopt']

    def test_ca_cert_data_is_trusted(self):
        configuration = Configuration()
        configuration.ca_cert_data = TEST_CA_PEM
        context = self._sslopt(configuration)['context']
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        subjects = [c['subject'] for c in context.get_ca_certs()]
        self.assertEqual(subjects, [((('commonName', 'ws-client-test-ca'),),)])

    def test_ca_cert_data_respects_assert_hostname(self):
        configuration = Configuration()
        configuration.ca_cert_data = TEST_CA_PEM
        configuration.assert_hostname = False
        context = self._sslopt(configuration)['context']
        self.assertFalse(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_ca_cert_data_with_ssl_ca_cert_trusts_both(self):
        configuration = Configuration()
        configuration.ca_cert_data = TEST_CA_PEM
        configuration.ssl_ca_cert = certifi.where()
        context = self._sslopt(configuration)['context']
        self.assertGreater(len(context.get_ca_certs()), 1)

    def test_no_context_without_ca_cert_data(self):
        sslopt = self._sslopt(Configuration())
        self.assertNotIn('context', sslopt)
        self.assertEqual(sslopt['cert_reqs'], ssl.CERT_REQUIRED)

    def test_no_context_when_verify_ssl_is_off(self):
        configuration = Configuration()
        configuration.ca_cert_data = TEST_CA_PEM
        configuration.verify_ssl = False
        sslopt = self._sslopt(configuration)
        self.assertNotIn('context', sslopt)
        self.assertEqual(sslopt['cert_reqs'], ssl.CERT_NONE)


class WSClientPingPongTest(unittest.TestCase):
    def setUp(self):
        self.config_mock = MagicMock()
        self.config_mock.assert_hostname = False
        self.config_mock.api_key = {}
        self.config_mock.proxy = None
        self.config_mock.ssl_ca_cert = None
        self.config_mock.cert_file = None
        self.config_mock.key_file = None
        self.config_mock.verify_ssl = True
        self.config_mock.keep_alive = False
        self.config_mock.socket_options = None

    def _make_client(self, mock_ws, **kwargs):
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_create.return_value = mock_ws
            return WSClient(self.config_mock, "wss://test", headers=None,
                            capture_all=True, **kwargs)

    def test_ping_worker_sends_ping(self):
        """Verify background thread sends ping frames at ping_interval."""
        mock_ws = MagicMock()
        mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
        mock_ws.connected = True
        client = self._make_client(mock_ws, ping_interval=0.01)
        try:
            time.sleep(0.05)
            self.assertTrue(mock_ws.ping.called)
        finally:
            client.close()
            client._ping_thread.join(timeout=1)
            self.assertFalse(client._ping_thread.is_alive())

    def test_ping_opt_in_and_invalid_intervals(self):
        """Verify app-level pings stay opt-in and skip non-positive or bool values."""
        mock_ws = MagicMock()
        mock_ws.connected = True
        for interval in (None, 0, -5, True):
            client = self._make_client(mock_ws, ping_interval=interval)
            try:
                self.assertIsNone(client._ping_thread)
            finally:
                client.close()

    def test_update_responds_to_ping_with_single_pong(self):
        """Verify receiving a PING frame responds with exactly one PONG frame."""
        server_sock, client_sock = socket.socketpair()
        try:
            ws = websocket.WebSocket()
            ws.sock = client_sock
            ws.connected = True
            client = self._make_client(ws)

            ping_payload = b'heartbeat-test'
            ping_frame = websocket.ABNF(
                1, 0, 0, 0, websocket.ABNF.OPCODE_PING, 0, ping_payload).format()
            close_frame = websocket.ABNF(
                1, 0, 0, 0, websocket.ABNF.OPCODE_CLOSE, 0, b'\x03\xe8').format()
            server_sock.sendall(ping_frame + close_frame)

            with patch.object(ws, 'pong', wraps=ws.pong) as mock_pong:
                client.update(timeout=2)
                mock_pong.assert_called_once_with(ping_payload)
        finally:
            server_sock.close()
            client_sock.close()
            client.close()

    def test_update_handles_pong_frame_without_error(self):
        """Verify receiving a PONG frame is tolerated cleanly in update()."""
        server_sock, client_sock = socket.socketpair()
        try:
            ws = websocket.WebSocket()
            ws.sock = client_sock
            ws.connected = True
            client = self._make_client(ws)

            pong_frame = websocket.ABNF(
                1, 0, 0, 0, websocket.ABNF.OPCODE_PONG, 0, b'').format()
            close_frame = websocket.ABNF(
                1, 0, 0, 0, websocket.ABNF.OPCODE_CLOSE, 0, b'\x03\xe8').format()
            server_sock.sendall(pong_frame + close_frame)

            client.update(timeout=2)
            self.assertFalse(client.is_open())
        finally:
            server_sock.close()
            client_sock.close()
            client.close()

    def test_keep_alive_config_does_not_start_ping_thread(self):
        """Verify keep_alive=True only configures TCP keepalive, not app-level pings."""
        self.config_mock.keep_alive = True
        mock_ws = MagicMock()
        mock_ws.connected = True
        client = self._make_client(mock_ws)
        try:
            self.assertIsNone(client._ping_interval)
            self.assertIsNone(client._ping_thread)
        finally:
            client.close()

    def test_create_websocket_applies_keepalive_socket_options(self):
        """Verify create_websocket applies TCP keepalive socket options when keep_alive=True."""
        config = Configuration()
        config.keep_alive = True
        with patch.object(ws_client_module, 'WebSocket', autospec=True) as mock_ws_cls:
            mock_ws = mock_ws_cls.return_value
            mock_sock = MagicMock()
            mock_ws.sock = mock_sock
            ws_client_module.create_websocket(config, "ws://example.com")
            mock_sock.setsockopt.assert_any_call(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)

    def test_create_websocket_applies_custom_socket_options(self):
        """Verify create_websocket applies custom socket_options if configured."""
        config = Configuration()
        custom_opts = [(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)]
        config.socket_options = custom_opts
        with patch.object(ws_client_module, 'WebSocket', autospec=True) as mock_ws_cls:
            mock_ws = mock_ws_cls.return_value
            mock_sock = MagicMock()
            mock_ws.sock = mock_sock
            ws_client_module.create_websocket(config, "ws://example.com")
            mock_sock.setsockopt.assert_called_with(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    def test_stream_request_forwards_ping_interval(self):
        """Verify stream._websocket_request forwards ping_interval only when provided."""
        config = Configuration()
        api_client = MagicMock()
        api_client.configuration = config

        class DummyApi:
            def __init__(self, client):
                self.api_client = client
            def sample_call(self, *args, **kwargs):
                return self.api_client.call_api('GET', 'https://example.com')

        dummy = DummyApi(api_client)

        received_kwargs = {}
        def mock_ws_request(conf, method, url, **kwargs):
            received_kwargs.clear()
            received_kwargs.update(kwargs)
            return ws_client_module.WSResponse("ok", 200)

        from kubernetes.stream.stream import _websocket_request

        _websocket_request(mock_ws_request, None, dummy.sample_call, ping_interval=25)
        self.assertEqual(received_kwargs.get('ping_interval'), 25)
        self.assertNotIn('ping_timeout', received_kwargs)

        _websocket_request(mock_ws_request, None, dummy.sample_call)
        self.assertNotIn('ping_interval', received_kwargs)

    def test_portforward_proxy_handles_ping_frame_with_single_pong(self):
        """Verify PortForward._proxy handles incoming PING frame with a single PONG."""
        server_sock, client_sock = socket.socketpair()
        try:
            ws = websocket.WebSocket()
            ws.sock = client_sock
            ws.connected = True

            ping_payload = b'pf-ping'
            ping_frame = websocket.ABNF(
                1, 0, 0, 0, websocket.ABNF.OPCODE_PING, 0, ping_payload).format()
            close_frame = websocket.ABNF(
                1, 0, 0, 0, websocket.ABNF.OPCODE_CLOSE, 0, b'\x03\xe8').format()
            server_sock.sendall(ping_frame + close_frame)

            with patch.object(ws, 'pong', wraps=ws.pong) as mock_pong:
                pf = ws_client_module.PortForward(ws, [8080])
                try:
                    time.sleep(0.1)
                    mock_pong.assert_called_once_with(ping_payload)
                finally:
                    pf.close()
        finally:
            server_sock.close()
            client_sock.close()


class WSClientReturnCodeTest(unittest.TestCase):

    def setUp(self):
        self.config_mock = MagicMock()
        self.config_mock.assert_hostname = False
        self.config_mock.api_key = {}
        self.config_mock.proxy = None
        self.config_mock.ssl_ca_cert = None
        self.config_mock.cert_file = None
        self.config_mock.key_file = None
        self.config_mock.verify_ssl = True

    def _make_client(self, mock_ws=None, binary=False):
        if mock_ws is None:
            mock_ws = MagicMock()
            mock_ws.subprotocol = V5_CHANNEL_PROTOCOL
            mock_ws.connected = True
        with patch.object(ws_client_module, 'create_websocket') as mock_create:
            mock_create.return_value = mock_ws
            return WSClient(
                self.config_mock, "wss://test", headers=None,
                capture_all=True, binary=binary)

    def test_returncode_none_while_open(self):
        client = self._make_client()
        self.assertIsNone(client.returncode)

    def test_returncode_success_and_idempotent(self):
        client = self._make_client()
        client._connected = False
        client._channels[ERROR_CHANNEL] = (
            '{"metadata": {}, "status": "Success"}'
        )
        self.assertEqual(client.returncode, 0)
        self.assertEqual(client.returncode, 0)

    def test_returncode_nonzero_exit_code(self):
        client = self._make_client()
        client._connected = False
        client._channels[ERROR_CHANNEL] = (
            '{"metadata": {}, "status": "Failure", '
            '"reason": "NonZeroExitCode", '
            '"details": {"causes": [{"reason": "ExitCode", "message": "1"}]}}'
        )
        self.assertEqual(client.returncode, 1)
        self.assertEqual(client.returncode, 1)

    def test_returncode_prefers_exit_code_cause(self):
        client = self._make_client()
        client._connected = False
        client._channels[ERROR_CHANNEL] = (
            '{"status": "Failure", "details": {"causes": ['
            '{"reason": "Other", "message": "99"}, '
            '{"reason": "ExitCode", "message": "42"}]}}'
        )
        self.assertEqual(client.returncode, 42)

    def test_returncode_binary_valid_payload(self):
        for payload, expected in (
            (b'{"metadata": {}, "status": "Success"}', 0),
            (
                b'{"status": "Failure", "details": '
                b'{"causes": [{"reason": "ExitCode", "message": "7"}]}}',
                7,
            ),
        ):
            with self.subTest(expected=expected):
                client = self._make_client(binary=True)
                client._connected = False
                client._channels[ERROR_CHANNEL] = payload
                self.assertEqual(client.returncode, expected)

    def test_returncode_empty_error_channel_returns_none(self):
        client = self._make_client()
        client._connected = False
        self.assertIsNone(client.returncode)

    def test_returncode_binary_empty_error_channel_returns_none(self):
        client = self._make_client(binary=True)
        client._connected = False
        self.assertIsNone(client.returncode)

    def test_returncode_malformed_or_invalid_payloads_return_none(self):
        payloads = (
            '{"status": "Failure", "message": "internal error"}',
            '{"status": "Failure", "details": null}',
            '{"status": "Failure", "details": {"causes": []}}',
            '{"status": "Failure", "details": {"causes": ["bad"]}}',
            '{"status": "Failure", "details": {"causes": [{}]}}',
            '{"status": "Failure", "details": {"causes": [{"message": "x"}]}}',
            '{"status": "Failure", '
            '"details": {"causes": [{"message": true}]}}',
            '{"status": "Failure", '
            '"details": {"causes": [{"message": false}]}}',
            '{"status": "Failure", "details": {"causes": [{"message": 1.5}]}}',
            'not-a-dict',
            ':\n  - [unclosed',
        )
        for payload in payloads:
            with self.subTest(payload=payload):
                client = self._make_client()
                client._connected = False
                client._channels[ERROR_CHANNEL] = payload
                self.assertIsNone(client.returncode)

    def test_returncode_binary_invalid_yaml_bytes_returns_none(self):
        client = self._make_client(binary=True)
        client._connected = False
        client._channels[ERROR_CHANNEL] = b'\x80\x81'
        self.assertIsNone(client.returncode)

    def test_read_all_preserves_error_channel_for_returncode(self):
        client = self._make_client()
        client._buffer(STDOUT_CHANNEL, "hello")
        client._buffer(STDERR_CHANNEL, "err")
        client._buffer(
            ERROR_CHANNEL,
            '{"status": "Failure", "details": {"causes": [{"message": "2"}]}}'
        )
        client._connected = False

        self.assertEqual(client.read_all(), "helloerr")
        self.assertNotIn(STDOUT_CHANNEL, client._channels)
        self.assertNotIn(STDERR_CHANNEL, client._channels)
        self.assertEqual(client.returncode, 2)

    def test_run_forever_read_all_and_returncode_over_socket(self):
        server_sock, client_sock = socket.socketpair()
        try:
            ws = websocket.WebSocket()
            ws.sock = client_sock
            ws.connected = True

            client = self._make_client(mock_ws=ws)

            stdout_frame = websocket.ABNF(
                1, 0, 0, 0, websocket.ABNF.OPCODE_BINARY, 0,
                bytes([STDOUT_CHANNEL]) + b'out\n').format()
            err_payload = (
                b'{"metadata":{},"status":"Failure",'
                b'"reason":"NonZeroExitCode",'
                b'"details":{"causes":[{"reason":"ExitCode","message":"1"}]}}'
            )
            error_frame = websocket.ABNF(
                1, 0, 0, 0, websocket.ABNF.OPCODE_BINARY, 0,
                bytes([ERROR_CHANNEL]) + err_payload).format()
            close_frame = websocket.ABNF(
                1, 0, 0, 0, websocket.ABNF.OPCODE_CLOSE, 0,
                b'\x03\xe8').format()
            server_sock.sendall(stdout_frame + error_frame + close_frame)

            client.run_forever(timeout=5)
            self.assertEqual(client.read_all(), 'out\n')
            self.assertEqual(client.returncode, 1)
        finally:
            server_sock.close()
            client_sock.close()


if __name__ == '__main__':
    unittest.main()
