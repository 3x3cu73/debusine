#  Copyright 2023 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.

"""Test server for the tests."""
from dataclasses import dataclass
from datetime import datetime

from aiohttp import web
from aiohttp.test_utils import AioHTTPTestCase

from debusine.client.models import (
    OnWorkRequestCompleted,
    model_to_json_serializable_dict,
)


@dataclass
class ServerConfig:
    """Settings that define server's behaviour when receiving requests."""

    # On connection: succeeds or not
    connect_succeeds: bool = True


class DebusineAioHTTPTestCase(AioHTTPTestCase):
    """Test server for the debusine client websocket functionality."""

    WORK_REQUEST_ID = 10
    WORK_REQUEST_RESULT = "success"
    COMPLETED_AT = datetime.utcnow()

    def __init__(self, *args, **kwargs):
        """Initialise configuration of the server."""
        super().__init__(*args, **kwargs)

        self.server_config = ServerConfig()

    async def get_application(self):
        """
        Return an instance of aiohttp.web.Application with debusine endpoints.

        Used to test debusine client websocket related functionality.
        """

        async def connect(request):
            if not self.server_config.connect_succeeds:
                return

            ws = web.WebSocketResponse()
            await ws.prepare(request)

            await ws.send_json(
                model_to_json_serializable_dict(
                    OnWorkRequestCompleted(
                        work_request_id=self.WORK_REQUEST_ID,
                        result=self.WORK_REQUEST_RESULT,
                        completed_at=self.COMPLETED_AT,
                    )
                )
            )

            return ws

        debusine = web.Application()
        debusine.router.add_route(
            "GET", "/api/ws/1.0/work-request/on-completed/", connect
        )

        return debusine
