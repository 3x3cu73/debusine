# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Test for the Worker."""
import asyncio
import shutil
import socket
from unittest import mock

from aiohttp import ClientResponseError, RequestInfo, WSMessage, WSMsgType, web
from aiohttp.client_exceptions import ClientResponse
from aiohttp.test_utils import AioHTTPTestCase, unittest_run_loop
from aiohttp.web_exceptions import (
    HTTPCreated,
    HTTPForbidden,
    HTTPInternalServerError,
)

from yarl import URL

from debusine.worker import Worker
from debusine.worker.__main__ import main
from debusine.worker.tests.test_config import StringIOAutoRewind
from debusine.worker.tests.utils import temp_configuration


class WorkerTests(AioHTTPTestCase):
    """Test Worker class."""

    def setUp(self):
        """Initialize TestWorker"""
        super().setUp()
        self.worker = None

        self.stderr = StringIOAutoRewind()

        self.server_return_error = None

        self.server_last_data_received = None

        self.debusine_url = str(self.server.make_url(''))
        self.registered_token = None

        self.config, self.config_temp_directory = temp_configuration(
            {'debusine_url': self.debusine_url}
        )

    def tearDown(self):
        """Cleanup after test execution."""
        super().tearDown()

        """Delete resources allocated by setUp."""
        shutil.rmtree(self.config_temp_directory)

    async def tearDownAsync(self) -> None:
        """Asynchronous cleanup"""
        await super().tearDownAsync()
        if self.worker:
            await self.worker.close()

    def setup_valid_token(self):
        """Set a valid token in the test server and client configuration."""
        token = '6c931875627131b5135b7de3371c44'
        self.registered_token = token
        self.config.write_token(token)

    def setup_worker(self, config=None, connect=False):
        """Set a new worker to self.worker (with config or self.config)."""
        if config is None:
            config = self.config

        # Create the object in asynchronous code to avoid warning when
        # we create the internal ClientSession
        self.worker = Worker(stderr=self.stderr)
        self.worker.set_config_handler(config)

        if connect:
            self.async_run(self.worker.connect())

    def patch_worker(self, attribute, **kwargs):
        """Patch an attribute of the worker object"""
        patcher = mock.patch.object(self.worker, attribute)
        mocked = patcher.start()
        for key, value in kwargs.items():
            setattr(mocked, key, value)
        self.addCleanup(patcher.stop)
        return mocked

    def assert_stderr_equal(self, text):
        """Assert that self.stderr.read_all() is equal to text."""
        self.assertEqual(self.stderr.read_all(), text)

    async def get_application(self):
        """Return the Web Application. Used by AioHTTPTestCase."""

        async def debusine_register(request):
            if self.server_return_error:
                return web.Response(
                    body='error', status=self.server_return_error.status_code
                )

            self.server_last_data_received = await request.json()

            return web.Response(body='', status=HTTPCreated.status_code)

        async def debusine_connect(request):
            ws = web.WebSocketResponse()
            await ws.prepare(request)

            if request.headers.get('token') == self.registered_token:
                await ws.send_json({'msg': 'connected'})
                await ws.close()

            return ws

        debusine = web.Application()
        debusine.router.add_post('/api/1.0/worker/register/', debusine_register)
        debusine.router.add_get('/ws/1.0/worker/connect/', debusine_connect)

        return debusine

    @staticmethod
    def async_run(coroutine):
        """Run coroutine in an event loop"""
        loop = asyncio.get_event_loop()
        loop.run_until_complete(coroutine)

    def test_worker_init(self):
        """Init without any keyword"""
        worker = Worker()

        self.assertIsNone(worker._config)
        self.assertEqual(False, worker._connected)

    def test_set_config_handler(self):
        """worker.set_config_handler() sets the ConfigHandler"""
        worker = Worker()
        new_config = mock.sentinel

        worker.set_config_handler(new_config)

        self.assertIs(worker._config, new_config)

    def test_ensure_load_config(self):
        """_ensure_load_config loads configuration and is no-op afterwards"""
        self.setup_worker()

        self.worker._ensure_load_config()
        self.worker._ensure_load_config()  # second time triggers no-op code

        self.assertIsNotNone(self.worker._debusine_http_url)

    @unittest_run_loop
    async def test_ensure_has_session(self):
        """_ensure_session opens the client session"""
        self.setup_worker()

        self.worker._ensure_has_session()

        self.assertIsNotNone(self.worker._aiohttp_client_session)

    def test_registration_success(self):
        """
        Worker client registers successfully.

        Client creates a token, sends it to the server and save to the
        configuration.
        """
        # No token in the configuration
        self.assertIsNone(self.config.read_token())

        # Worker connects: it will create a token, send and save
        self.setup_worker(connect=True)

        # Server side token matches the token saved in the configuration.
        self.assertEqual(
            self.config.read_token(), self.server_last_data_received['token']
        )

        # Received expected fqdn
        self.assertEqual(
            socket.getfqdn(), self.server_last_data_received['fqdn']
        )

    def test_registration_failure(self):
        """
        Worker client registration failure.

        The server returns 403, the client raises WorkerRegistrationError.
        """
        self.server_return_error = HTTPForbidden

        with self.assertRaisesRegex(SystemExit, '7'):
            self.setup_worker(connect=True)

        self.assert_stderr_equal(
            'Could not register. Server HTTP status code: 403\n'
            'Body:\nerror\nExiting...\n'
        )

    def test_connection_success(self):
        """Worker client connects successfully"""
        self.setup_valid_token()

        self.setup_worker(connect=True)

        self.assertTrue(self.worker._connected)

    def test_connection_failure(self):
        """Worker client cannot connect: invalid token"""
        self.registered_token = 'f924ba0099588bf6'

        self.config.write_token('e3c0284')

        self.setup_worker(connect=True)

        self.assertFalse(self.worker._connected)

    @unittest_run_loop
    async def test_connection_reset_error(self):
        """Worker client handles ConnectionResetError exception"""
        self.setup_valid_token()
        self.setup_worker()
        self.patch_worker("_process_message", side_effect=ConnectionResetError)
        mock_wait_before_reconnect = self.patch_worker(
            "_wait_before_reconnect",
            side_effect=[None],
        )

        with self.assertRaises(RuntimeError):
            await self.worker.connect()

        # It tried twice to connect: once before the call to
        # Worker._wait_before_reconnect and once when it has been executed
        self.assert_stderr_equal(
            'ConnectionResetError, will reconnect\n'
            'ConnectionResetError, will reconnect\n'
        )

        # It's called twice: first it returns None and the second time raises
        # and exception because side_effect=[None]
        self.assertEqual(mock_wait_before_reconnect.call_count, 2)

    @unittest_run_loop
    async def test_connection_read_error(self):
        """Worker cannot read data from the server (low level disconnection)"""
        self.setup_worker()
        mock_post = self.patch_worker(
            "_post",
            side_effect=ClientResponseError(
                RequestInfo(URL('https://test.com'), '', {}), ClientResponse
            ),
        )
        with self.assertRaisesRegex(SystemExit, '7'):
            await self.worker.connect()

        self.assert_stderr_equal(
            'Could not register. Server HTTP status code: 0\n'
            'Body:\nNot available\nExiting...\n'
        )
        self.assertTrue(mock_post.called)

    def test_connection_rejected(self):
        """Worker tries to connect, server returns 500."""
        self.server_return_error = HTTPInternalServerError

        with self.assertRaisesRegex(SystemExit, '7'):
            self.setup_worker(connect=True)

        self.assert_stderr_equal(
            'Could not register. Server HTTP status code: 500\n'
            'Body:\nerror\nExiting...\n'
        )

    @unittest_run_loop
    async def test_connection_error_connection_refused(self):
        """Worker client cannot connect: connection refused"""
        # Because the token exists the worker will try to connect
        # instead of to register
        self.config.write_token('e3c0284')

        await self.server.close()

        self.setup_worker()
        mock_method = self.patch_worker(
            "_wait_before_reconnect",
            side_effect=[None, None],
        )

        with self.assertRaises(RuntimeError):
            await self.worker.connect()

        # Assert that it tried three times to connect
        # The first one Work._wait_before_reconnect wasn't called, then
        # twice before Work._wait_before_reconnect returns None twice
        self.assertEqual(self.stderr.read_all().count('Error connecting:'), 3)

        # It's called three times: twice return None and once raises
        # and exception because side_effect=[None, None]
        self.assertEqual(mock_method.call_count, 3)

    def test_wait_before_reconnect(self):
        """Worker._wait_before_reconnect prints to stderr"""
        self.setup_worker(connect=True)

        self.worker._wait_before_reconnect(sleep=lambda x: None)

        self.assertRegex(
            self.stderr.read_all(), r'Trying to reconnect in \d+ seconds\n'
        )

    def test_process_message_connected(self):
        """Worker._process_message marks Worker as connected."""
        self.setup_worker(self.config)
        self.assertFalse(self.worker._connected)

        msg = WSMessage(WSMsgType.TEXT, '{"msg": "connected"}', None)

        message_processed = self.worker._process_message(msg)

        self.assertTrue(message_processed)
        self.assertTrue(self.worker._connected)

    def test_process_message_invalid_msg(self):
        """Worker._process_message returns False."""
        msg = WSMessage(WSMsgType.TEXT, '{"msg": "something"}', None)

        self.setup_worker()

        message_processed = self.worker._process_message(msg)

        self.assertFalse(message_processed)

    def test_process_message_txt_without_msg_key(self):
        """Worker._process_message returns False for."""
        msg = WSMessage(WSMsgType.TEXT, '{"foo": "bar"}', None)
        self.setup_worker()

        message_processed = self.worker._process_message(msg)

        self.assertFalse(message_processed)

    def test_process_message_non_text_type(self):
        """Worker._process_message returns False for non-text type."""
        msg = WSMessage(WSMsgType.PING, None, None)
        self.setup_worker()

        message_processed = self.worker._process_message(msg)

        self.assertFalse(message_processed)

    def test_process_message_invalid_msg_type(self):
        """Worker._process_message return False for an invalid message type."""
        msg = 'Something not an instance of WMessage'

        self.setup_worker()

        message_processed = self.worker._process_message(msg)

        self.assertFalse(message_processed)

        self.assert_stderr_equal(
            "Worker._process_message: unexpected type: <class 'str'> is not an "
            "instance of <class 'aiohttp.http_websocket.WSMessage'>\n"
        )

    def test_process_message_invalid_json(self):
        """Worker._process_message return False if the JSON is invalid."""
        msg = WSMessage(WSMsgType.TEXT, '{[', None)

        self.setup_worker()

        message_processed = self.worker._process_message(msg)

        self.assertFalse(message_processed)

    @unittest_run_loop
    async def test_invalid_configuration_missing_debusine_url(self):
        """Worker() raises an exception: debusine_url is not in [General]."""
        config, config_temp_directory = temp_configuration({})
        self.setup_worker(config)

        with self.assertRaisesRegex(SystemExit, '2'):
            await self.worker.main()

        shutil.rmtree(config_temp_directory)

        self.assert_stderr_equal(
            f'Missing required key "debusine_url" in General '
            f'section in the configuration file '
            f'({config.active_configuration_file})\n'
        )

    @unittest_run_loop
    async def test_invalid_configuration_missing_general_section(self):
        """Worker() raises an exception: [General] section is not available."""
        config, config_temp_directory = temp_configuration({}, 'Connection')
        self.setup_worker(config)

        with self.assertRaisesRegex(SystemExit, '2'):
            await self.worker.main()

        shutil.rmtree(config_temp_directory)

        self.assert_stderr_equal(
            f'Missing required section "General" in the configuration file '
            f'({config.active_configuration_file})\n'
        )

    @unittest_run_loop
    async def test_main_calls_connect(self):
        """Ensure worker.main() calls worker.connect()"""
        self.setup_worker()
        mock_connect = self.patch_worker("connect")

        await self.worker.main()

        mock_connect.assert_awaited()

    def test_main_entry_point(self):
        """Ensure worker's main entry point calls Worker().main()"""
        with mock.patch("debusine.worker.__main__.Worker.main") as mocked_main:
            main([])
            mocked_main.assert_awaited_once()
