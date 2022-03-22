# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Consumers for the server application."""
import asyncio
import json
import logging
from typing import Optional

from asgiref.sync import async_to_sync

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from django.db.models.signals import post_save

from debusine.db.models import Token, Worker
from debusine.server.scheduler import schedule_for_worker

logger = logging.getLogger(__name__)


class WorkerConsumer(AsyncWebsocketConsumer):
    """Implement server-side of a Worker.

    After the client worker connects to the server: WorkerConsumer
    requests information, send tasks, etc.
    """

    # Call self._send_dynamic_metadata_request() every
    # REQUEST_DYNAMIC_METADATA_SECONDS
    REQUEST_DYNAMIC_METADATA_SECONDS = 3600

    def __init__(self, *args, **kwargs):
        """Initialise WorkerConsumer member variables."""
        super().__init__(*args, **kwargs)
        self._worker: Optional[Worker] = None
        self._request_dynamic_metadata_task = None

    async def connect(self):
        """Worker client is connecting."""
        await self.accept()

        token_key = self._get_header_value('token')

        if token_key is None:
            await self.send(
                text_data=json.dumps(
                    {
                        'type': 'connection_rejected',
                        'reason': 'Missing required header: "token"',
                    }
                ),
                close=True,
            )
            logger.info('Client rejected. Did not receive token key')
            return

        token = await database_sync_to_async(Token.objects.get_token_or_none)(
            token_key
        )

        if token is None:
            await self.send(
                text_data=json.dumps(
                    {
                        'type': 'connection_rejected',
                        'reason': f'Invalid token: "{token_key}"',
                    }
                ),
                close=True,
            )
            logger.info('Client rejected. Received token key: %s', token_key)
            return

        self._worker = getattr(token, 'worker', None)

        if self._worker is None:
            await self.send(
                text_data=json.dumps(
                    {
                        'type': 'connection_rejected',
                        'reason': f'Token without associated worker. '
                        f'Token: "{token_key}"',
                    }
                ),
                close=True,
            )
            logger.info(
                'Client rejected. No associated worker to the token. '
                'Received token key: %s',
                token_key,
            )
            return

        await self.channel_layer.group_add(
            self._worker.token.key, self.channel_name
        )

        # When the Worker changes (for example it gets connected,
        # the dynamic_metadata is changed, etc.) it tries to schedule
        # a task for the worker
        post_save.connect(self._schedule, sender=Worker)

        await database_sync_to_async(self._worker.mark_connected)()

        self._request_dynamic_metadata_task = asyncio.create_task(
            self._dynamic_metadata_refresher(),
            name='dynamic_metadata_refresher',
        )

        logger.info('Client connected. Token key: %s', token_key)

    def _schedule(self, instance, **kwargs):
        # The method parameter **kwargs must exist. If it does not exit
        # Django raises ValidationError only when settings.DEBUG=True
        # (note that Django tests are executed with DEBUG=False, this would
        # be problematic when testing debusine with DEBUG=True)
        if instance != self._worker:
            return

        work_request = schedule_for_worker(self._worker)

        if work_request:
            self._send_work_request_available()

    def _send_work_request_available(self):
        async_to_sync(self.send)(
            text_data=json.dumps(
                {
                    "type": "websocket.send",
                    "text": "work_request_available",
                }
            )
        )

    async def _dynamic_metadata_refresher(self):
        while True:
            await asyncio.sleep(self.REQUEST_DYNAMIC_METADATA_SECONDS)
            await self._send_dynamic_metadata_request()

    async def _send_dynamic_metadata_request(self):
        await self.send(
            text_data=json.dumps(
                {
                    "type": "websocket.send",
                    "text": "request_dynamic_metadata",
                }
            )
        )

    async def disconnect(self, close_code):  # noqa: U100
        """Worker client disconnects."""
        if self._request_dynamic_metadata_task:
            self._request_dynamic_metadata_task.cancel()

        if self._worker:
            await self.channel_layer.group_discard(
                self._worker.token.key, self.channel_name
            )

            await database_sync_to_async(self._worker.mark_disconnected)()

    def _get_header_value(self, header_field_name: str) -> Optional[str]:
        """
        Return the value of the header @p key from self.scope['headers'].

        The value is encoded in str.

        Return None if @p key is not found in self.scope['headers']
        """
        encoded_header_field_name = header_field_name.lower().encode('utf-8')

        for name, value in self.scope['headers']:
            if name == encoded_header_field_name:
                return value.decode('utf-8')

        return None
