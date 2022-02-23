# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Test utility classes to help to test the Worker"""
from dataclasses import dataclass
from typing import Optional

from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase
from aiohttp.web_exceptions import HTTPClientError, HTTPCreated, HTTPNoContent

from multidict import CIMultiDictProxy


@dataclass
class ServerConfig:
    """Settings that define server's behaviour when receiving requests"""

    registered_token: Optional[str] = None
    response_error: Optional[HTTPClientError] = None
    server_request_dynamic_metadata: bool = False


@dataclass
class RequestStorage:
    """Storage for the latest requests received by the server's endpoints"""

    json_content: Optional[dict] = None
    path: Optional[str] = None

    # the token received from the Worker matched the registered_token
    # from the server's registered_token
    is_authenticated: bool = False

    # received headers
    headers: Optional[CIMultiDictProxy] = None


class DebusineAioHTTPTestCase(AioHTTPTestCase):
    """
    Implement get_application(): returns a Debusine test server

    Tests can set up the test server behaviour (see
    DebusineAioHTTPTestCase.server_config) and saves the latest request in
    DebusineAioHTTPTestCase.server_latest_request
    """

    def __init__(self, *args, **kwargs):
        """Initialise configuration of the server"""
        super().__init__(*args, **kwargs)

        # server_config changes what the server returns to the Worker:
        # errors, responses, requests, etc.
        self.server_config = ServerConfig()

        # server_latest_request stores the latest request to help tests
        # investigate what was requested
        self.server_latest_request: Optional[RequestStorage] = None

    async def _update_latest_request_information(self, request):
        """Save request information to self.server_latest_request"""
        self.server_latest_request = RequestStorage()
        self.server_latest_request.json_content = await request.json()
        self.server_latest_request.path = request.path
        self.server_latest_request.is_authenticated = (
            'token' in request.headers
            and request.headers['token'] == self.server_config.registered_token
        )

        self.server_latest_request.headers = request.headers

    async def get_application(self):
        """
        Return an instance of aiohttp.web.Application with debusine endpoints

        Return server that will save requests for the tests to verify
        what was requested. Allows (via self.server_config) to change its
        behaviour.
        """

        async def register(request):
            await self._update_latest_request_information(request)

            if self.server_config.response_error is not None:
                return web.Response(
                    body='error',
                    status=self.server_config.response_error.status_code,
                )

            return web.Response(body='', status=HTTPCreated.status_code)

        async def dynamic_metadata_received(request):
            await self._update_latest_request_information(request)

            return web.Response(status=HTTPNoContent.status_code)

        async def connect(request):
            ws = web.WebSocketResponse()
            await ws.prepare(request)

            if (
                request.headers.get('token')
                == self.server_config.registered_token
            ):
                await ws.send_json({'msg': 'connected'})

            if self.server_config.server_request_dynamic_metadata:
                await ws.send_json({'msg': 'request_dynamic_metadata'})

            await ws.close()

            return ws

        async def collect_request_information(request):
            """Save the request to be tested"""
            await self._update_latest_request_information(request)
            return web.Response(status=HTTPNoContent.status_code)

        debusine = web.Application()
        debusine.router.add_post('/api/1.0/worker/register/', register)
        debusine.router.add_get('/ws/1.0/worker/connect/', connect)
        debusine.router.add_put(
            '/api/1.0/worker/dynamic-metadata/',
            dynamic_metadata_received,
        )
        debusine.router.add_put(
            '/collect_request_information/', collect_request_information
        )
        debusine.router.add_post(
            '/collect_request_information/', collect_request_information
        )
        return debusine
