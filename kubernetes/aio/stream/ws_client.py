# Licensed under the Apache License, Version 2.0 (the "License"); you may
# not use this file except in compliance with the License. You may obtain
# a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations
# under the License.

from __future__ import annotations

import codecs
import json
from contextlib import AbstractAsyncContextManager
from typing import Any, Literal, cast, overload
from urllib.parse import urlencode, urlparse, urlunparse

from aiohttp import ClientWebSocketResponse, WSMsgType

from kubernetes.aio.client import ApiClient
from kubernetes.aio.client.configuration import Configuration
from kubernetes.aio.client.rest import RESTResponse

RequestTimeout = float | tuple[float | None, float | None] | None

STDIN_CHANNEL = 0
STDOUT_CHANNEL = 1
STDERR_CHANNEL = 2
ERROR_CHANNEL = 3
RESIZE_CHANNEL = 4
CLOSE_CHANNEL = 255

V4_CHANNEL_PROTOCOL = 'v4.channel.k8s.io'
V5_CHANNEL_PROTOCOL = 'v5.channel.k8s.io'


def get_websocket_url(url: str) -> str:
    parsed_url = urlparse(url)
    parts = list(parsed_url)
    if parsed_url.scheme == 'http':
        parts[0] = 'ws'
    elif parsed_url.scheme == 'https':
        parts[0] = 'wss'
    return urlunparse(parts)


class WsResponse(RESTResponse):

    def __init__(
        self,
        status: int,
        data: bytes,
        response: AbstractAsyncContextManager[ClientWebSocketResponse] | None = None,
    ) -> None:
        self.status = status
        self.data = cast(Any, data)
        self.response = response
        # Command output is plain text. Without a content type the generated
        # client parses output that happens to be valid JSON.
        self._headers: dict[str, str] = {
            'content-type': 'text/plain; charset=utf-8',
        }
        self.reason = None

    @property
    def headers(self) -> dict[str, str]:
        return self._headers

    async def read(self) -> bytes:  # type: ignore[override, unused-ignore]
        return cast(bytes, self.data)

    def getheaders(self) -> dict[str, str]:
        return self.headers

    def getheader(self, name: str, default: str | None = None) -> str | None:
        return self.headers.get(name, default)


class WsApiClient(ApiClient):
    """Async exec transport.

    Preloaded responses incrementally decode UTF-8 stdout and stderr with
    replacement for invalid bytes and honor v5 binary channel close frames.
    Without preloading, the raw aiohttp WebSocket is returned; callers are
    responsible for channel framing and close messages. Explicitly empty
    Sec-WebSocket-Protocol headers are rejected.
    """

    def __init__(
        self,
        configuration: Configuration | None = None,
        header_name: str | None = None,
        header_value: str | None = None,
        cookie: str | None = None,
        pool_threads: int = 1,
        heartbeat: float | None = None,
    ) -> None:
        super().__init__(configuration, header_name, header_value, cookie)
        self.heartbeat = heartbeat

    @classmethod
    def parse_error_data(cls, error_data: str | bytes) -> int:
        """
        Parse data received on ERROR_CHANNEL and return the command exit code.
        """
        error_data_json = json.loads(error_data)
        if error_data_json.get("status") == "Success":
            return 0
        return int(error_data_json["details"]["causes"][0]['message'])

    async def call_api(
        self,
        method: str,
        url: str,
        header_params: dict[str, str] | None = None,
        body: Any = None,
        post_params: list[tuple[str, Any]] | None = None,
        _request_timeout: RequestTimeout = None,
        _preload_content: bool = True,
    ) -> WsResponse:
        response = await self.request(
            method,
            url,
            headers=header_params,
            body=body,
            post_params=post_params,
            _request_timeout=_request_timeout,
            _preload_content=_preload_content,
        )
        if _preload_content:
            return cast(WsResponse, response)
        return WsResponse(
            200,
            b'',
            response=cast(
                'AbstractAsyncContextManager[ClientWebSocketResponse]',
                response,
            ),
        )

    @overload
    async def request(
        self,
        method: str,
        url: str,
        query_params: list[tuple[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
        post_params: list[tuple[str, Any]] | None = None,
        body: Any = None,
        _preload_content: Literal[True] = True,
        _request_timeout: RequestTimeout = None,
    ) -> WsResponse: ...

    @overload
    async def request(
        self,
        method: str,
        url: str,
        query_params: list[tuple[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
        post_params: list[tuple[str, Any]] | None = None,
        body: Any = None,
        *,
        _preload_content: Literal[False],
        _request_timeout: RequestTimeout = None,
    ) -> AbstractAsyncContextManager[ClientWebSocketResponse]: ...

    @overload
    async def request(
        self,
        method: str,
        url: str,
        query_params: list[tuple[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
        post_params: list[tuple[str, Any]] | None = None,
        body: Any = None,
        _preload_content: bool = True,
        _request_timeout: RequestTimeout = None,
    ) -> WsResponse | AbstractAsyncContextManager[ClientWebSocketResponse]: ...

    async def request(
        self,
        method: str,
        url: str,
        query_params: list[tuple[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
        post_params: list[tuple[str, Any]] | None = None,
        body: Any = None,
        _preload_content: bool = True,
        _request_timeout: RequestTimeout = None,
    ) -> WsResponse | AbstractAsyncContextManager[ClientWebSocketResponse]:

        # Expand command parameter list to indivitual command params
        if query_params:
            new_query_params: list[tuple[str, Any]] = []
            for key, value in query_params:
                if key == 'command' and isinstance(value, list):
                    for command in value:
                        new_query_params.append((key, command))
                else:
                    new_query_params.append((key, value))
            query_params = new_query_params

        headers = headers.copy() if headers is not None else {}
        protocol_header = next(
            (key for key in headers if key.lower() == 'sec-websocket-protocol'),
            None,
        )
        if protocol_header is None:
            protocols = [V5_CHANNEL_PROTOCOL, V4_CHANNEL_PROTOCOL]
            headers['sec-websocket-protocol'] = ','.join(protocols)
        else:
            protocols = [
                protocol.strip()
                for protocol in headers[protocol_header].split(',')
                if protocol.strip()
            ]
            if not protocols:
                raise ValueError('Sec-WebSocket-Protocol must not be empty')

        if query_params:
            url += '?' + urlencode(query_params)

        url = get_websocket_url(url)
        pool_manager = self.rest_client.pool_manager
        if pool_manager is None:
            pool_manager = self.rest_client._create_pool_manager()
            self.rest_client.pool_manager = pool_manager

        if _preload_content:

            resp_all = ''
            decoders = {
                channel: codecs.getincrementaldecoder('utf-8')('replace')
                for channel in (STDOUT_CHANNEL, STDERR_CHANNEL)
            }
            async with pool_manager.ws_connect(
                url, headers=headers, protocols=protocols,
                heartbeat=self.heartbeat,
            ) as ws:
                async for msg in ws:
                    if msg.type == WSMsgType.ERROR:
                        raise cast(BaseException, ws.exception() or msg.data)
                    if msg.type not in (WSMsgType.BINARY, WSMsgType.TEXT):
                        continue
                    data = msg.data
                    if not data:
                        continue
                    channel = (
                        data[0]
                        if isinstance(data, bytes)
                        else ord(cast(str, data)[0])
                    )
                    if channel == CLOSE_CHANNEL:
                        if (
                            msg.type == WSMsgType.BINARY
                            and len(data) == 2
                            and ws.protocol == V5_CHANNEL_PROTOCOL
                        ):
                            decoder = decoders.pop(data[1], None)
                            if decoder is not None:
                                resp_all += decoder.decode(b'', final=True)
                        continue
                    if channel not in decoders:
                        continue
                    data = data[1:]
                    if isinstance(data, str):
                        data = data.encode('utf-8')
                    resp_all += decoders[channel].decode(data)

            for decoder in decoders.values():
                resp_all += decoder.decode(b'', final=True)

            return WsResponse(200, resp_all.encode('utf-8'))

        else:

            # ws_connect defaults to decoding text on aiohttp versions with
            # a generic ClientWebSocketResponse.
            return cast(
                'AbstractAsyncContextManager[ClientWebSocketResponse]',
                pool_manager.ws_connect(
                    url, headers=headers, protocols=protocols,
                    heartbeat=self.heartbeat,
                ),
            )
