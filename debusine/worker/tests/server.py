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
from aiohttp.web_exceptions import (
    HTTPClientError,
    HTTPCreated,
    HTTPNoContent,
)

from multidict import CIMultiDictProxy


@dataclass
class ServerConfig:
    """Settings that define server's behaviour when receiving requests"""

    registered_token: Optional[str] = None
    response_error: Optional[HTTPClientError] = None
    request_dynamic_metadata: bool = False
    send_work_request_available: bool = False

    # True: send a WorkRequest to the worker. False: HTTP 204 empty content
    get_next_for_worker_success: bool = True


@dataclass
class RequestStorage:
    """Storage for the latest requests received by the server's endpoints"""

    method: Optional[str] = None
    path: Optional[str] = None
    json_content: Optional[dict] = None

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

    SAMPLE_SBUILD_DATA = {
        "input": {
            "source_package_url": (
                "http://deb.debian.org/pool/pillow_8.1.2+dfsg-0.3.dsc"
            )
        },
        "distribution": "bullseye",
        "host_architecture": "amd64",
        "build_components": [
            "any",
            "all",
        ],
        "sbuild_options": [
            "--post-build-commands=/usr/local/bin/post-process %SBUILD_CHANGES",
        ],
    }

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
        self.server_latest_request.method = request.method
        self.server_latest_request.path = request.path

        if request.method in ('PUT', 'POST'):
            self.server_latest_request.json_content = await request.json()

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
                await ws.send_json({'text': 'connected'})

            if self.server_config.request_dynamic_metadata:
                await ws.send_json({'text': 'request_dynamic_metadata'})
            if self.server_config.send_work_request_available:
                await ws.send_json(
                    {
                        'text': 'work_request_available',
                    }
                )

            await ws.close()

            return ws

        async def get_next_for_worker(request):
            """Return next_work_request"""
            await self._update_latest_request_information(request)

            if self.server_config.get_next_for_worker_success:
                task_data = {
                    "input": {
                        "source_package_url": (
                            "http://deb.debian.org/pool/"
                            "pillow_8.1.2+dfsg-0.3.dsc"
                        )
                    },
                    "distribution": "bullseye",
                    "host_architecture": "amd64",
                    "build_components": [
                        "any",
                        "all",
                    ],
                    "sbuild_options": [
                        "--post-build-commands=/usr/local/bin/"
                        "post-process %SBUILD_CHANGES",
                    ],
                }

                next_work_request = {
                    'id': 52,
                    'task_name': 'sbuild',
                    'created_at': '2022-01-05T11:14:22.242178Z',
                    'started_at': None,
                    'completed_at': None,
                    'duration': None,
                    'worker': 58,
                    'task_data': task_data,
                    'status': 'running',
                    'result': '',
                }

                return web.json_response(next_work_request)
            else:
                return web.json_response(status=HTTPNoContent.status_code)

        async def work_request_completed(request):
            """Receive the success/failure of the execution of a WorkRequest"""
            await self._update_latest_request_information(request)

            # work_request_id = request.match_info['work_request_id']

            return web.json_response({})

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

        debusine.router.add_get(
            '/api/1.0/work-request/get-next-for-worker/', get_next_for_worker
        )

        debusine.router.add_put(
            r'/api/1.0/work-request/{work_request_id:\d+}/completed/',
            work_request_completed,
        )

        debusine.router.add_get(
            '/collect_request_information/', collect_request_information
        )
        debusine.router.add_put(
            '/collect_request_information/', collect_request_information
        )
        debusine.router.add_post(
            '/collect_request_information/', collect_request_information
        )
        return debusine
