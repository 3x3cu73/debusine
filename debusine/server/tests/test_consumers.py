# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for consumers."""
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator

from django.test import TransactionTestCase
from django.utils import timezone

from debusine.db.models import Token, Worker
from debusine.server import consumers
from debusine.server.consumers import WorkerConsumer


class WorkerConsumerTests(TransactionTestCase):
    """Tests for the WorkerConsumer class."""

    @database_sync_to_async
    def _create_worker(self):
        return Worker.objects.create(
            name='computer.lan',
            registered_at=timezone.now(),
            token=Token.objects.create(),
        )

    async def _connect(self, *, token_key):
        headers = [(b'User-Agent', b'A user agent')]

        if token_key:
            headers.append((b'token', token_key.encode('utf-8')))

        communicator = WebsocketCommunicator(
            consumers.WorkerConsumer.as_asgi(),
            'ws/1.0/worker/connect/',
            headers=headers,
        )

        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        return communicator

    async def test_connect_valid_token(self):
        """Connect succeeds and nothing is received."""
        worker = await self._create_worker()

        communicator = await self._connect(token_key=worker.token.key)

        self.assertTrue(await communicator.receive_nothing())

        await communicator.disconnect()

    async def test_connect_invalid_token(self):
        """
        Connect succeeds and an error message is returned.

        The token does not exist.
        """
        communicator = await self._connect(token_key='does-not-exist')

        # Assert that the server returns that the token does not exist
        self.assertDictEqual(
            await communicator.receive_json_from(),
            {
                'type': 'connection_rejected',
                'reason': 'Invalid token: "does-not-exist"',
            },
        )

        # Assert that the communication is closed
        self.assertDictEqual(
            await communicator.receive_output(), {'type': 'websocket.close'}
        )

    async def test_connected_token_without_worker(self):
        """
        Connect succeeds and an error message is returned.

        Token without a worker.
        """
        token = await database_sync_to_async(
            Token.objects.create, thread_sensitive=True
        )()

        communicator = await self._connect(token_key=token.key)

        # Assert that the server returns that the token does not exist
        self.assertDictEqual(
            await communicator.receive_json_from(),
            {
                'type': 'connection_rejected',
                'reason': 'Token without associated worker. '
                f'Token: "{token.key}"',
            },
        )

        # Assert that the communication is closed
        self.assertDictEqual(
            await communicator.receive_output(), {'type': 'websocket.close'}
        )

    async def test_connect_without_token(self):
        """Connect succeeds and an error message is returned."""
        communicator = await self._connect(token_key=None)

        # Assert that the server returns that the token header is missing
        self.assertDictEqual(
            await communicator.receive_json_from(),
            {
                'type': 'connection_rejected',
                'reason': 'Missing required header: "token"',
            },
        )

        # Assert that the communication is closed
        self.assertDictEqual(
            await communicator.receive_output(), {'type': 'websocket.close'}
        )

    async def test_disconnect(self):
        """Disconnect marks the Worker as disconnected."""
        worker = await self._create_worker()

        communicator = await self._connect(token_key=worker.token.key)

        self.assertTrue(await communicator.receive_nothing())

        await database_sync_to_async(
            worker.refresh_from_db, thread_sensitive=True
        )()
        self.assertTrue(worker.connected())

        await communicator.disconnect()

        await database_sync_to_async(
            worker.refresh_from_db, thread_sensitive=True
        )()

        self.assertFalse(worker.connected())

    def test_get_header_value_key_found(self):
        """WorkerConsumer._get_header_value return the key (str)."""
        worker = WorkerConsumer()

        token = '1fb371ea69dca7b'

        worker.scope = {'headers': [(b'token', token.encode('utf-8'))]}

        self.assertEqual(worker._get_header_value('token'), token)

    def test_get_header_value_key_not_found(self):
        """WorkerConsumer._get_header_value return None when key not found."""
        worker = WorkerConsumer()

        worker.scope = {'headers': []}

        self.assertIsNone(worker._get_header_value('token'))

    def test_disconnect_while_not_connected(self):
        """WorkerConsumer.disconnect() works even if not connected"""
        worker = WorkerConsumer()
        worker.disconnect(0)
