# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Consumers for the server application."""

import json
import logging
from typing import Optional

from asgiref.sync import async_to_sync

from channels.generic.websocket import WebsocketConsumer

from debusine.db.models import Token

logger = logging.getLogger(__name__)


class WorkerConsumer(WebsocketConsumer):
    """Implement server-side of a Worker.

    After the client worker connects to the server: WorkerConsumer
    requests information, send tasks, etc.
    """

    def __init__(self, *args, **kwargs):
        """Initialise WorkerConsumer member variables."""
        super().__init__(*args, **kwargs)
        self._worker = None

    def connect(self):
        """Worker client is connecting."""
        self.accept()

        token_key = self._get_header_value('token')

        if token_key is None:
            self.send(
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

        token = Token.objects.get_token_or_none(token_key)

        if token is None:
            self.send(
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
            self.send(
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

        self._worker.mark_connected()
        async_to_sync(self.channel_layer.group_add)(
            self._worker.token.key, self.channel_name
        )
        logger.info('Client connected. Token key: %s', token_key)

    def disconnect(self, close_code):
        """Worker client disconnects."""
        if self._worker:
            async_to_sync(self.channel_layer.group_discard)(
                self._worker.token.key, self.channel_name
            )

            self._worker.mark_disconnected()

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
