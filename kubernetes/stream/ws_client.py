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
from base64 import urlsafe_b64decode
import codecs
from collections.abc import Mapping, Sequence
from io import BytesIO, StringIO
import select
import socket
import ssl
import threading
import time
from typing import Any, NoReturn, Protocol
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import certifi
import yaml
from websocket import ABNF, WebSocket, WebSocketConnectionClosedException, enableTrace

from kubernetes.client.configuration import Configuration
from kubernetes.client.exceptions import ApiException, ApiValueError
from kubernetes.utils.keepalive import tcp_keepalive_socket_options

RequestTimeout = float | tuple[float | None, float | None] | None

STDIN_CHANNEL = 0
STDOUT_CHANNEL = 1
STDERR_CHANNEL = 2
ERROR_CHANNEL = 3
RESIZE_CHANNEL = 4
CLOSE_CHANNEL = 255

V4_CHANNEL_PROTOCOL = "v4.channel.k8s.io"
V5_CHANNEL_PROTOCOL = "v5.channel.k8s.io"

class _IgnoredIO:
    def write(self, _x: str | bytes) -> None:
        pass

    def getvalue(self) -> NoReturn:
        raise TypeError("Tried to read_all() from a WSClient configured to not capture. Did you mean `capture_all=True`?")


class WSClient:
    def __init__(
        self,
        configuration: Configuration,
        url: str,
        headers: Mapping[str, str] | None,
        capture_all: bool,
        binary: bool = False,
        _request_timeout: RequestTimeout = None,
        ping_interval: float | None = None,
    ) -> None:
        """A websocket client with support for channels.

            Exec command uses different channels for different streams. for
        example, 0 is stdin, 1 is stdout and 2 is stderr. Some other API calls
        like port forwarding can forward different pods' streams to different
        channels.
        """
        self._connected: bool = False
        self._channels: dict[int, Any] = {}
        self._closed_channels: set[int] = set()
        self._decoders: dict[int, codecs.IncrementalDecoder] = {}
        self.subprotocol: str | None = None
        self.binary: bool = binary
        self.newline: str | bytes = '\n' if not self.binary else b'\n'
        self._all: StringIO | BytesIO | _IgnoredIO
        if capture_all:
            self._all = StringIO() if not self.binary else BytesIO()
        else:
            self._all = _IgnoredIO()
        self.sock: WebSocket = create_websocket(
            configuration, url, headers, _request_timeout=_request_timeout)
        self.subprotocol = getattr(self.sock, 'subprotocol', None)
        if not self.subprotocol and self.sock:
            headers_dict = self.sock.getheaders()
            if headers_dict:
                for k, v in headers_dict.items():
                    if k.lower() == 'sec-websocket-protocol':
                        self.subprotocol = v
                        break
        self._connected = True
        self._returncode: int | None = None

        self._ping_interval: float | None = ping_interval
        self._ping_stop_event: threading.Event = threading.Event()
        self._ping_thread: threading.Thread | None = None

        if (not isinstance(self._ping_interval, bool)
                and isinstance(self._ping_interval, (int, float))
                and self._ping_interval > 0):
            self._ping_thread = threading.Thread(
                name="Kubernetes WSClient ping worker",
                target=self._send_ping_worker
            )
            self._ping_thread.daemon = True
            self._ping_thread.start()

    def _send_ping_worker(self) -> None:
        while not self._ping_stop_event.wait(timeout=self._ping_interval):
            if not self.is_open() or not self.sock:
                break
            try:
                self.sock.ping()
            except Exception:
                break

    def peek_channel(self, channel: int, timeout: float | None = 0) -> Any:
        """Peek a channel and return part of the input,
        empty string otherwise."""
        if channel in self._closed_channels and channel not in self._channels:
            return b"" if self.binary else ""
        self.update(timeout=timeout)
        if channel in self._channels:
            return self._channels[channel]
        return b"" if self.binary else ""

    def read_channel(self, channel: int, timeout: float | None = 0) -> Any:
        """Read data from a channel."""
        if channel in self._closed_channels and channel not in self._channels:
            return b"" if self.binary else ""
        if channel not in self._channels:
            ret = self.peek_channel(channel, timeout)
        else:
            ret = self._channels[channel]
        if channel in self._channels:
            del self._channels[channel]
        return ret

    def readline_channel(self, channel: int, timeout: float | None = None) -> Any:
        """Read a line from a channel."""
        if timeout is None:
            timeout = float("inf")
        start = time.time()
        while self.is_open() and time.time() - start < timeout:
            # Always try to drain the channel first
            if channel in self._channels:
                data = self._channels[channel]
                if self.newline in data:
                    index = data.find(self.newline)
                    ret = data[:index]
                    data = data[index+1:]
                    if data:
                        self._channels[channel] = data
                    else:
                        del self._channels[channel]
                    return ret

            if channel in self._closed_channels:
                if channel in self._channels:
                    ret = self._channels[channel]
                    del self._channels[channel]
                    return ret
                return b"" if self.binary else ""

            self.update(timeout=(timeout - time.time() + start))
        return b"" if self.binary else ""

    def write_channel(self, channel: int, data: str | bytes) -> None:
        """Write data to a channel."""
        # check if we're writing binary data or not
        if isinstance(data, bytes):
            opcode = ABNF.OPCODE_BINARY
            payload: bytes | str = bytes(chr(channel), "ascii") + data
        else:
            opcode = ABNF.OPCODE_TEXT
            payload = chr(channel) + data
        self.sock.send(payload, opcode=opcode)

    def close_channel(self, channel: int) -> None:
        """Close a channel (v5 protocol only)."""
        if self.subprotocol != V5_CHANNEL_PROTOCOL:
            return
        data = bytes([CLOSE_CHANNEL, channel])
        self.sock.send(data, opcode=ABNF.OPCODE_BINARY)
        self._closed_channels.add(channel)

    def peek_stdout(self, timeout: float | None = 0) -> Any:
        """Same as peek_channel with channel=1."""
        return self.peek_channel(STDOUT_CHANNEL, timeout=timeout)

    def read_stdout(self, timeout: float | None = None) -> Any:
        """Same as read_channel with channel=1."""
        return self.read_channel(STDOUT_CHANNEL, timeout=timeout)

    def readline_stdout(self, timeout: float | None = None) -> Any:
        """Same as readline_channel with channel=1."""
        return self.readline_channel(STDOUT_CHANNEL, timeout=timeout)

    def peek_stderr(self, timeout: float | None = 0) -> Any:
        """Same as peek_channel with channel=2."""
        return self.peek_channel(STDERR_CHANNEL, timeout=timeout)

    def read_stderr(self, timeout: float | None = None) -> Any:
        """Same as read_channel with channel=2."""
        return self.read_channel(STDERR_CHANNEL, timeout=timeout)

    def readline_stderr(self, timeout: float | None = None) -> Any:
        """Same as readline_channel with channel=2."""
        return self.readline_channel(STDERR_CHANNEL, timeout=timeout)

    def read_all(self) -> Any:
        """Return buffered data received on stdout and stderr channels.
        This is useful for non-interactive call where a set of command passed
        to the API call and their result is needed after the call is concluded.
        Should be called after run_forever() or update()

        TODO: Maybe we can process this and return a more meaningful map with
        channels mapped for each input.
        """
        out = self._all.getvalue()
        self._all = self._all.__class__()
        self._channels.pop(STDOUT_CHANNEL, None)
        self._channels.pop(STDERR_CHANNEL, None)
        return out

    def is_open(self) -> bool:
        """True if the connection is still alive."""
        return self._connected

    def write_stdin(self, data: str | bytes) -> None:
        """The same as write_channel with channel=0."""
        self.write_channel(STDIN_CHANNEL, data)

    def _frames_immediately_available(self) -> bool:
        """Return True if at least one more frame is already waiting on
        the socket and can be read without blocking."""
        # Prefer poll over select for the same reasons as in update().
        sock = self.sock.sock
        if sock is None:
            return False
        # A TLS socket decrypts a whole record at a time, so the next frames
        # may already be in its buffer with nothing left on the raw socket for
        # poll() to see. update() makes the same check before reading.
        if isinstance(sock, ssl.SSLSocket) and sock.pending():
            return True
        if hasattr(select, "poll"):
            poll = select.poll()
            poll.register(sock, select.POLLIN)
            r: Any = poll.poll(0)
            poll.unregister(sock)
        else:
            r, _, _ = select.select((sock, ), (), (), 0)
        return bool(r)

    def _decode(self, channel: int, data: bytes) -> str:
        """Decode text received on a channel. A character whose bytes are
        split across two frames is kept until the rest of it arrives."""
        if channel not in self._decoders:
            self._decoders[channel] = codecs.getincrementaldecoder("utf-8")("replace")
        return self._decoders[channel].decode(data)

    def _flush_decoder(self, channel: int) -> None:
        """Buffer what is left of an incomplete character once no more data
        can arrive on a channel."""
        decoder = self._decoders.pop(channel, None)
        if decoder is not None:
            self._buffer(channel, decoder.decode(b"", final=True))

    def _buffer(self, channel: int, payload: str | bytes) -> None:
        """Add received data to the buffers of a channel."""
        if not payload:
            return
        if channel in [STDOUT_CHANNEL, STDERR_CHANNEL]:
            # keeping all messages in the order they received
            # for non-blocking call.
            self._all.write(payload)  # type: ignore[arg-type]
        if channel not in self._channels:
            self._channels[channel] = payload
        else:
            self._channels[channel] += payload

    def update(self, timeout: float | None = 0) -> None:
        """Update channel buffers with all complete frames of input that
        are available, waiting at most `timeout` seconds for the first
        one."""
        if not self.is_open():
            return
        if not self.sock.connected:
            self._connected = False
            return

        sock = self.sock.sock
        if sock is None:
            self._connected = False
            return

        # SSL sockets decrypt an entire TLS record at a time, so a previous
        # recv_data_frame() call may have pulled the bytes of the next frames
        # off the socket already: those frames sit decrypted in the
        # SSLSocket's internal buffer, invisible to select()/poll() on the
        # underlying socket. Without this check the buffered frames would
        # only be delivered once new data arrives on the socket, and would be
        # lost if it never does.
        r: Any
        if isinstance(sock, ssl.SSLSocket) and sock.pending():
            r = True
        # The options here are:
        # select.select() - this will work on most OS, however, it has a
        #                   limitation of only able to read fd numbers up to 1024.
        #                   i.e. does not scale well. This was the original
        #                   implementation.
        # select.poll()   - this will work on most unix based OS, but not as
        #                   efficient as epoll. Will work for fd numbers above 1024.
        # select.epoll()  - newest and most efficient way of polling.
        #                   However, only works on linux.
        elif hasattr(select, "poll"):
            poll = select.poll()
            poll.register(sock, select.POLLIN)
            if timeout is not None and timeout != float("inf"):
                timeout *= 1_000  # poll method uses milliseconds as the time unit
            else:
                timeout = None
            r = poll.poll(timeout)
            poll.unregister(sock)
        else:
            if timeout == float("inf"):
                timeout = None
            r, _, _ = select.select(
                (sock, ), (), (), timeout)

        while r:
            op_code, frame = self.sock.recv_data_frame(True)
            if op_code == ABNF.OPCODE_CLOSE:
                self._connected = False
                if hasattr(self, '_ping_stop_event') and self._ping_stop_event:
                    self._ping_stop_event.set()
                for channel in list(self._decoders):
                    self._flush_decoder(channel)
                return
            elif op_code == ABNF.OPCODE_BINARY or op_code == ABNF.OPCODE_TEXT:
                raw_data = frame.data
                if len(raw_data) > 0:
                    # Parse channel from raw bytes to support v5 CLOSE signal AND avoid charset issues
                    channel = raw_data[0]
                    # In Py3, iterating bytes gives int, but indexing bytes gives int.
                    # websocket-client frame.data might be bytes.

                    if channel == CLOSE_CHANNEL and self.subprotocol == V5_CHANNEL_PROTOCOL:  # v5 CLOSE
                        if len(raw_data) > 1:
                            # data[1] is already int in Py3 bytes
                            close_chan = raw_data[1]
                            self._closed_channels.add(close_chan)
                            self._flush_decoder(close_chan)
                        return

                    payload: bytes | str = raw_data[1:]
                    # Decode data if expected text
                    if not self.binary and isinstance(payload, bytes):
                        payload = self._decode(channel, payload)

                    self._buffer(channel, payload)

            # Output larger than the websocket frame size (e.g. long exec
            # stdout) arrives as a sequence of frames. Consume every frame
            # that is already available before returning, otherwise callers
            # reading a channel after a single update() would see the
            # output truncated at a frame boundary.
            r = self._frames_immediately_available()

    def run_forever(self, timeout: RequestTimeout = None) -> None:
        """Wait till connection is closed or timeout reached. Buffer any input
        received during this time."""
        try:
            read_timeout: float | None
            if isinstance(timeout, tuple) and len(timeout) == 2:
                read_timeout = timeout[1]
            else:
                read_timeout = timeout
            if read_timeout:
                start = time.time()
                while self.is_open() and time.time() - start < read_timeout:
                    self.update(timeout=(read_timeout - time.time() + start))
                return
            while self.is_open():
                self.update(timeout=None)
        finally:
            if hasattr(self, '_ping_stop_event') and self._ping_stop_event:
                self._ping_stop_event.set()

    @staticmethod
    def _extract_exit_code(status: dict[str, Any]) -> int | None:
        details = status.get('details')
        if not isinstance(details, dict):
            return None
        causes = details.get('causes')
        if not isinstance(causes, list) or not causes:
            return None
        cause = next(
            (c for c in causes
             if isinstance(c, dict) and c.get('reason') == 'ExitCode'),
            causes[0] if isinstance(causes[0], dict) else None,
        )
        if cause is None:
            return None
        msg = cause.get('message')
        if isinstance(msg, bool) or not isinstance(msg, (int, str)):
            return None
        try:
            return int(msg)
        except ValueError:
            return None

    @classmethod
    def _parse_returncode(cls, err: Any) -> int | None:
        if not err:
            return None
        try:
            status = yaml.safe_load(err)
        except yaml.YAMLError:
            return None
        if not isinstance(status, dict):
            return None
        if status.get('status') == "Success":
            return 0
        return cls._extract_exit_code(status)

    @property
    def returncode(self) -> int | None:
        """
        The return code. A None value indicates that the process hasn't
        terminated yet or no valid exit status was received on ERROR_CHANNEL.
        """
        if self.is_open():
            return None
        if self._returncode is None:
            err = self.read_channel(ERROR_CHANNEL)
            self._returncode = self._parse_returncode(err)
        return self._returncode

    def close(self, **kwargs: Any) -> None:
        """
        close websocket connection.
        """
        self._connected = False
        if hasattr(self, '_ping_stop_event') and self._ping_stop_event:
            self._ping_stop_event.set()
        if self.sock:
            self.sock.close(**kwargs)


class WSResponse:

    def __init__(self, data: Any, status: int) -> None:
        self.status = status
        self.data = data

    def getheader(self, name: str, default: str | None = None) -> str | None:
        """Returns a given response header."""
        return None


class PortForwardSocket(Protocol):
    """Socket wrapper interface returned by PortForward.socket()."""

    def setsockopt(self, level: int, optname: int, value: Any) -> None: ...
    def __getattr__(self, name: str) -> Any: ...


class PortForward:
    def __init__(self, websocket: WebSocket, ports: Sequence[int]) -> None:
        """A websocket client with support for port forwarding.

        Port Forward command sends on 2 channels per port, a read/write
        data channel and a read only error channel. Both channels are sent an
        initial frame containing the port number that channel is associated with.
        """

        self.websocket = websocket
        self.local_ports: dict[int, PortForward._Port] = {}
        for ix, port_number in enumerate(ports):
            self.local_ports[port_number] = self._Port(ix, port_number)
        # There is a thread run per PortForward instance which performs the translation between the
        # raw socket data sent by the python application and the websocket protocol. This thread
        # terminates after either side has closed all ports, and after flushing all pending data.
        proxy = threading.Thread(
            name="Kubernetes port forward proxy: %s" % ', '.join([str(port) for port in ports]),
            target=self._proxy
        )
        proxy.daemon = True
        proxy.start()

    @property
    def connected(self) -> bool:
        return bool(self.websocket.connected)

    def socket(self, port_number: int) -> PortForwardSocket:
        if port_number not in self.local_ports:
            raise ValueError("Invalid port number")
        return self.local_ports[port_number].socket

    def error(self, port_number: int) -> str | None:
        if port_number not in self.local_ports:
            raise ValueError("Invalid port number")
        return self.local_ports[port_number].error

    def close(self) -> None:
        for port in self.local_ports.values():
            port.socket.close()

    class _Port:
        def __init__(self, ix: int, port_number: int) -> None:
            # The remote port number
            self.port_number = port_number
            # The websocket channel byte number for this port
            self.channel = bytes((ix * 2,))
            # A socket pair is created to provide a means of translating the data flow
            # between the python application and the kubernetes websocket. The self.python
            # half of the socket pair is used by the _proxy method to receive and send data
            # to the running python application.
            s, self.python = socket.socketpair()
            # The self.socket half of the pair is used by the python application to send
            # and receive data to the eventual pod port. It is wrapped in the _Socket class
            # because a socket pair is an AF_UNIX socket, not a AF_INET socket. This allows
            # intercepting setting AF_INET socket options that would error against an AF_UNIX
            # socket.
            self.socket = self._Socket(s)
            # Data accumulated from the websocket to be sent to the python application.
            self.data: bytes = b''
            # All data sent from kubernetes on the port error channel.
            self.error: str | None = None

        class _Socket:
            def __init__(self, sock: socket.socket) -> None:
                self._socket = sock

            def __getattr__(self, name: str) -> Any:
                return getattr(self._socket, name)

            def setsockopt(self, level: int, optname: int, value: Any) -> None:
                # The following socket option is not valid with a socket created from socketpair,
                # and is set by the http.client.HTTPConnection.connect method.
                if level == socket.IPPROTO_TCP and optname == socket.TCP_NODELAY:
                    return
                self._socket.setsockopt(level, optname, value)

    # Proxy all socket data between the python code and the kubernetes websocket.
    def _proxy(self) -> None:
        channel_ports: list[PortForward._Port] = []
        channel_initialized: list[bool] = []
        local_ports: dict[socket.socket, PortForward._Port] = {}
        for port in self.local_ports.values():
            # Setup the data channel for this port number
            channel_ports.append(port)
            channel_initialized.append(False)
            # Setup the error channel for this port number
            channel_ports.append(port)
            channel_initialized.append(False)
            port.python.setblocking(True)
            local_ports[port.python] = port
        # The data to send on the websocket socket
        kubernetes_data = b''
        while True:
            rlist: list[Any] = []  # List of sockets to read from
            wlist: list[Any] = []  # List of sockets to write to
            if self.websocket.connected:
                rlist.append(self.websocket)
                if kubernetes_data:
                    wlist.append(self.websocket)
            local_all_closed = True
            for port in self.local_ports.values():
                if port.python.fileno() != -1:
                    if self.websocket.connected:
                        rlist.append(port.python)
                        if port.data:
                            wlist.append(port.python)
                        local_all_closed = False
                    else:
                        if port.data:
                            wlist.append(port.python)
                            local_all_closed = False
                        else:
                            port.python.close()
            if local_all_closed and not (self.websocket.connected and kubernetes_data):
                self.websocket.close()
                return
            r, w, _ = select.select(rlist, wlist, [])
            for sock in r:
                if sock == self.websocket:
                    pending = True
                    while pending:
                        try:
                            opcode, frame = self.websocket.recv_data_frame(True)
                        except WebSocketConnectionClosedException:
                            for port in self.local_ports.values():
                                port.python.close()
                            return
                        if opcode == ABNF.OPCODE_BINARY:
                            if not frame.data:
                                raise RuntimeError("Unexpected frame data size")
                            channel = frame.data[0]
                            if channel >= len(channel_ports):
                                raise RuntimeError("Unexpected channel number: %s" % channel)
                            port = channel_ports[channel]
                            if channel_initialized[channel]:
                                if channel % 2:
                                    if port.error is None:
                                        port.error = ''
                                    port.error += frame.data[1:].decode()
                                    port.python.close()
                                else:
                                    port.data += frame.data[1:]
                            else:
                                if len(frame.data) != 3:
                                    raise RuntimeError(
                                        "Unexpected initial channel frame data size"
                                    )
                                port_number = frame.data[1:2][0] + (frame.data[2:3][0] * 256)
                                if port_number != port.port_number:
                                    raise RuntimeError(
                                        "Unexpected port number in initial channel frame: %s" % port_number
                                    )
                                channel_initialized[channel] = True
                        elif opcode not in (ABNF.OPCODE_PING, ABNF.OPCODE_PONG, ABNF.OPCODE_CLOSE):
                            raise RuntimeError("Unexpected websocket opcode: %s" % opcode)
                        if not (isinstance(self.websocket.sock, ssl.SSLSocket) and self.websocket.sock.pending()):
                            pending = False
                else:
                    port = local_ports[sock]
                    if port.python.fileno() != -1:
                        data = port.python.recv(1024 * 1024)
                        if data:
                            kubernetes_data += ABNF.create_frame(
                                port.channel + data,
                                ABNF.OPCODE_BINARY,
                            ).format()
                        else:
                            port.python.close()
            for sock in w:
                if sock == self.websocket:
                    if self.websocket.sock is None:
                        continue
                    sent = self.websocket.sock.send(kubernetes_data)
                    kubernetes_data = kubernetes_data[sent:]
                else:
                    port = local_ports[sock]
                    if port.python.fileno() != -1:
                        sent = port.python.send(port.data)
                        port.data = port.data[sent:]


def get_websocket_url(
    url: str,
    query_params: Sequence[tuple[str, Any]] | None = None,
) -> str:
    parsed_url = urlparse(url)
    parts = list(parsed_url)
    if parsed_url.scheme == 'http':
        parts[0] = 'ws'
    elif parsed_url.scheme == 'https':
        parts[0] = 'wss'
    if query_params:
        query: list[tuple[str, Any]] = []
        for key, value in query_params:
            if key == 'command' and isinstance(value, list):
                for command in value:
                    query.append((key, command))
            else:
                query.append((key, value))
        if query:
            parts[4] = urlencode(query)
    return urlunparse(parts)


def _ssl_context_with_ca_data(configuration: Configuration) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if configuration.assert_hostname is not None:
        context.check_hostname = bool(configuration.assert_hostname)
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile=configuration.ssl_ca_cert,
                                  cadata=configuration.ca_cert_data)
    # websocket-client ignores certfile and keyfile when a context is given
    if configuration.cert_file:
        context.load_cert_chain(configuration.cert_file,
                                configuration.key_file)
    return context


def create_websocket(
    configuration: Configuration,
    url: str,
    headers: Mapping[str, str] | None = None,
    _request_timeout: RequestTimeout = None,
) -> WebSocket:
    enableTrace(False)

    # We just need to pass the Authorization, ignore all the other
    # http headers we get from the generated code
    header: list[str] = []
    lower_headers = {k.lower(): v for k, v in headers.items()} if headers else {}
    if 'authorization' in lower_headers:
        header.append("authorization: %s" % lower_headers['authorization'])
    if 'sec-websocket-protocol' in lower_headers:
        header.append("sec-websocket-protocol: %s" %
                      lower_headers['sec-websocket-protocol'])
    else:
        header.append("sec-websocket-protocol: %s,%s" % (V5_CHANNEL_PROTOCOL, V4_CHANNEL_PROTOCOL))

    ssl_opts: dict[str, Any]
    if url.startswith('wss://') and configuration.verify_ssl:
        ssl_opts = {
            'cert_reqs': ssl.CERT_REQUIRED,
            'ca_certs': configuration.ssl_ca_cert or certifi.where(),
        }
        if configuration.assert_hostname is not None:
            ssl_opts['check_hostname'] = configuration.assert_hostname
        if configuration.ca_cert_data:
            # websocket-client has no option for CA data, so trust it through
            # an SSL context, the same way the REST client does.
            ssl_opts['context'] = _ssl_context_with_ca_data(configuration)
    else:
        ssl_opts = {'cert_reqs': ssl.CERT_NONE}

    if configuration.cert_file:
        ssl_opts['certfile'] = configuration.cert_file
    if configuration.key_file:
        ssl_opts['keyfile'] = configuration.key_file
    if configuration.tls_server_name:
        ssl_opts['server_hostname'] = configuration.tls_server_name

    websocket = WebSocket(sslopt=ssl_opts, skip_utf8_validation=False)
    connect_opt: dict[str, Any] = {
         'header': header
    }

    read_timeout: float | None = None
    if _request_timeout:
        if isinstance(_request_timeout, (int, float)):
            connect_opt['timeout'] = _request_timeout
            read_timeout = _request_timeout
        elif isinstance(_request_timeout, tuple) and len(_request_timeout) == 2:
            if _request_timeout[0] is not None:
                connect_opt['timeout'] = _request_timeout[0]
            read_timeout = _request_timeout[1]

    if configuration.proxy or configuration.proxy_headers:
        connect_opt = websocket_proxycare(connect_opt, configuration, url, headers)

    websocket.connect(url, **connect_opt)  # type: ignore[no-untyped-call]
    if _request_timeout is not None:
        websocket.settimeout(read_timeout)
    if hasattr(websocket, 'sock') and websocket.sock:
        try:
            socket_options = getattr(configuration, 'socket_options', None)
            if isinstance(socket_options, (list, tuple)):
                for opt in socket_options:
                    websocket.sock.setsockopt(*opt)
            elif getattr(configuration, 'keep_alive', False) is True:
                for opt in tcp_keepalive_socket_options():
                    websocket.sock.setsockopt(*opt)
        except (OSError, socket.error, AttributeError):
            pass
    return websocket


def websocket_proxycare(
    connect_opt: dict[str, Any],
    configuration: Configuration,
    url: str | None,
    headers: Mapping[str, str] | None,
) -> dict[str, Any]:
    """ An internal function to be called in api-client when a websocket
        create is requested.
    """
    if configuration.no_proxy:
        connect_opt.update({ 'http_no_proxy': configuration.no_proxy.split(',') })

    if configuration.proxy:
        proxy_url = urlparse(configuration.proxy)
        connect_opt.update({'http_proxy_host': proxy_url.hostname, 'http_proxy_port': proxy_url.port})
    if configuration.proxy_headers:
        for key, value in configuration.proxy_headers.items():
            if key.lower() == 'proxy-authorization' and value.startswith('Basic'):
                parts = value.split()
                if len(parts) < 2:
                    raise ApiValueError(
                        "Invalid proxy-authorization header: missing Basic credentials")
                auth = urlsafe_b64decode(parts[1]).decode().split(':', 1)
                if len(auth) != 2:
                    raise ApiValueError(
                        "Invalid proxy-authorization header: Basic credentials "
                        "must be in the form 'user:password'")
                connect_opt.update({'http_proxy_auth': (auth[0], auth[1]) })
    return(connect_opt)


def websocket_call(
    configuration: Configuration,
    _method: str,
    url: str,
    **kwargs: Any,
) -> WSClient | WSResponse:
    """An internal function to be called in api-client when a websocket
    connection is required. method, url, and kwargs are the parameters of
    apiClient.request method."""

    url = get_websocket_url(url, kwargs.get("query_params"))
    headers = kwargs.get("headers")
    _request_timeout = kwargs.get("_request_timeout", 60)
    _preload_content = kwargs.get("_preload_content", True)
    capture_all = kwargs.get("capture_all", True)
    binary = kwargs.get('binary', False)
    ping_interval = kwargs.get('ping_interval')
    try:
        client = WSClient(configuration, url, headers, capture_all, binary=binary,
                          _request_timeout=_request_timeout,
                          ping_interval=ping_interval)
        if not _preload_content:
            return client
        client.run_forever(timeout=_request_timeout)
        all_data = client.read_all()
        if binary:
            return WSResponse(data=all_data, status=200)
        else:
            return WSResponse(data='%s' % ''.join(all_data), status=200)
    except (Exception, KeyboardInterrupt, SystemExit) as e:
        raise ApiException(status=0, reason=str(e))


def portforward_call(
    configuration: Configuration,
    _method: str,
    url: str,
    **kwargs: Any,
) -> PortForward:
    """An internal function to be called in api-client when a websocket
    connection is required for port forwarding. args and kwargs are the
    parameters of apiClient.request method."""

    query_params = kwargs.get("query_params")
    if query_params is None:
        query_params = parse_qsl(urlparse(url).query, keep_blank_values=True)

    ports: list[int] = []
    for param, value in query_params:
        if param == 'ports':
            for port in value.split(','):
                try:
                    port_number = int(port)
                except ValueError:
                    raise ApiValueError("Invalid port number: %s" % port)
                if not (0 < port_number < 65536):
                    raise ApiValueError("Port number must be between 0 and 65536: %s" % port)
                if port_number in ports:
                    raise ApiValueError("Duplicate port numbers: %s" % port)
                ports.append(port_number)
    if not ports:
        raise ApiValueError("Missing required parameter `ports`")

    url = get_websocket_url(url, query_params)
    headers = kwargs.get("headers")

    try:
        websocket = create_websocket(configuration, url, headers,
                                     _request_timeout=kwargs.get("_request_timeout"))
        return PortForward(websocket, ports)
    except (Exception, KeyboardInterrupt, SystemExit) as e:
        raise ApiException(status=0, reason=str(e))
