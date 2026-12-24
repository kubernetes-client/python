# Copyright 2026 The Kubernetes Authors.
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

import asyncio
import socket
import unittest

import aiohttp

from kubernetes.aio.client.configuration import Configuration
from kubernetes.aio.client.rest import RESTClientObject
from kubernetes.utils.keepalive import tcp_keepalive_socket_options

KEEPALIVE_OPTIONS = [(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)]


def _connector_kwargs(configuration):
    """Build the connector and return the keyword arguments aiohttp received."""

    captured = {}

    async def build():
        real_connector = aiohttp.TCPConnector

        class RecordingConnector(real_connector):
            def __init__(self, **kwargs):
                captured.update(kwargs)
                super().__init__(**kwargs)

        aiohttp.TCPConnector = RecordingConnector
        try:
            client = RESTClientObject(configuration)
            connector = client._create_connector()
            await connector.close()
        finally:
            aiohttp.TCPConnector = real_connector

    asyncio.run(build())
    return captured


def _keepalive_of(factory):
    """Create a socket through ``factory`` and read SO_KEEPALIVE off it."""
    addr_info = socket.getaddrinfo("127.0.0.1", 80, type=socket.SOCK_STREAM)[0]
    sock = factory(addr_info)
    try:
        return sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE)
    finally:
        sock.close()


class TestAioSocketOptions(unittest.TestCase):
    def test_socket_options_are_forwarded_to_the_connector(self):
        configuration = Configuration(host="https://localhost")
        configuration.socket_options = KEEPALIVE_OPTIONS

        kwargs = _connector_kwargs(configuration)

        # aiohttp has no socket_options argument; the options travel through a factory
        self.assertNotIn("socket_options", kwargs)
        self.assertIn("socket_factory", kwargs)

    def test_socket_factory_applies_the_options(self):
        configuration = Configuration(host="https://localhost")
        configuration.socket_options = KEEPALIVE_OPTIONS

        factory = _connector_kwargs(configuration)["socket_factory"]

        self.assertEqual(_keepalive_of(factory), 1)

    def test_keep_alive_enables_tcp_keepalive(self):
        configuration = Configuration(host="https://localhost")
        configuration.keep_alive = True

        factory = _connector_kwargs(configuration)["socket_factory"]

        self.assertEqual(_keepalive_of(factory), 1)

    def test_socket_options_take_precedence_over_keep_alive(self):
        configuration = Configuration(host="https://localhost")
        configuration.keep_alive = True
        configuration.socket_options = [
            (socket.SOL_SOCKET, socket.SO_KEEPALIVE, 0)
        ]

        factory = _connector_kwargs(configuration)["socket_factory"]

        self.assertEqual(_keepalive_of(factory), 0)

    def test_no_socket_factory_without_options(self):
        kwargs = _connector_kwargs(Configuration(host="https://localhost"))

        self.assertNotIn("socket_factory", kwargs)


if __name__ == "__main__":
    unittest.main()
