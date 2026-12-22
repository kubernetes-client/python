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

from collections.abc import Callable, Mapping
from types import SimpleNamespace
from typing import Any, Literal, overload

from . import ws_client


def _websocket_request(
    websocket_request: Callable[..., Any],
    force_kwargs: Mapping[str, Any] | None,
    api_method: Callable[..., Any],
    *args: Any,
    **kwargs: Any,
) -> Any:
    """Call a generated API method using the WebSocket transport."""
    if force_kwargs:
        for kwarg, value in force_kwargs.items():
            kwargs[kwarg] = value
    api_client = api_method.__self__.api_client  # type: ignore[attr-defined]
    configuration = api_client.configuration
    preload_content = kwargs.pop('_preload_content', True)
    kwargs['_preload_content'] = False
    binary = kwargs.pop('binary', False)
    ping_interval = kwargs.pop('ping_interval', None)
    previous_call_api = api_client.call_api

    # Legacy-compatible generated methods preserve _preload_content=False
    # instead of emitting *_without_preload_content siblings. Keep generated
    # request serialization, then satisfy the raw-response shape it expects.
    def call_api(
        method: str,
        url: str,
        header_params: dict[str, Any] | None = None,
        body: Any = None,
        post_params: Any = None,
        _request_timeout: ws_client.RequestTimeout = None,
    ) -> SimpleNamespace:
        req_kwargs: dict[str, Any] = dict(
            headers=header_params,
            body=body,
            post_params=post_params,
            _request_timeout=_request_timeout,
            _preload_content=preload_content,
            binary=binary,
        )
        if ping_interval is not None:
            req_kwargs['ping_interval'] = ping_interval
        response = websocket_request(
            configuration,
            method,
            url,
            **req_kwargs,
        )
        return SimpleNamespace(
            response=response,
            status=response.status
            if isinstance(response, ws_client.WSResponse)
            else 200,
        )

    try:
        api_client.call_api = call_api
        response = api_method(*args, **kwargs)
    finally:
        api_client.call_api = previous_call_api

    if isinstance(response, ws_client.WSResponse):
        return response.data
    return response


@overload
def stream(
    api_method: Callable[..., Any],
    *args: Any,
    _preload_content: Literal[False],
    binary: bool = ...,
    ping_interval: float | None = ...,
    **kwargs: Any,
) -> ws_client.WSClient: ...


@overload
def stream(
    api_method: Callable[..., Any],
    *args: Any,
    _preload_content: Literal[True] = ...,
    binary: Literal[True],
    ping_interval: float | None = ...,
    **kwargs: Any,
) -> bytes: ...


@overload
def stream(
    api_method: Callable[..., Any],
    *args: Any,
    _preload_content: Literal[True] = ...,
    binary: Literal[False] = ...,
    ping_interval: float | None = ...,
    **kwargs: Any,
) -> str: ...


@overload
def stream(
    api_method: Callable[..., Any],
    *args: Any,
    _preload_content: Literal[True] = ...,
    binary: bool,
    ping_interval: float | None = ...,
    **kwargs: Any,
) -> str | bytes: ...


@overload
def stream(
    api_method: Callable[..., Any],
    *args: Any,
    _preload_content: bool = ...,
    binary: bool = ...,
    ping_interval: float | None = ...,
    **kwargs: Any,
) -> str | bytes | ws_client.WSClient: ...


def stream(
    api_method: Callable[..., Any],
    *args: Any,
    **kwargs: Any,
) -> Any:
    """Call a generated API method using the WebSocket exec/attach transport."""
    return _websocket_request(
        ws_client.websocket_call, None, api_method, *args, **kwargs
    )


def portforward(
    api_method: Callable[..., Any],
    *args: Any,
    **kwargs: Any,
) -> ws_client.PortForward:
    """Call a generated API method using the WebSocket port-forward transport."""
    result: ws_client.PortForward = _websocket_request(
        ws_client.portforward_call,
        {'_preload_content': False},
        api_method,
        *args,
        **kwargs,
    )
    return result
