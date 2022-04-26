# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Test for the Worker."""
import asyncio
import io
import socket
from unittest import mock
from unittest.mock import MagicMock

from aiohttp import ClientResponseError, RequestInfo, WSMessage, WSMsgType
from aiohttp.client_exceptions import ClientResponse
from aiohttp.test_utils import unittest_run_loop
from aiohttp.web_exceptions import (
    HTTPForbidden,
    HTTPInternalServerError,
)

from yarl import URL

from debusine.tasks import TaskConfigError
from debusine.tasks.sbuild import Sbuild
from debusine.test import TestHelpersMixin
from debusine.worker import Worker, system_information
from debusine.worker.__main__ import main
from debusine.worker.config import ConfigHandler
from debusine.worker.tests import server
from debusine.worker.tests.server import ServerConfig


class WorkerTests(TestHelpersMixin, server.DebusineAioHTTPTestCase):
    """Test Worker class."""

    def setUp(self):
        """Initialize TestWorker"""
        super().setUp()
        self.worker = None

        self.stderr = io.StringIO()

        self.debusine_url = str(self.server.make_url(''))

        self.config_temp_directory = self.create_temp_config_directory(
            {'General': {'debusine-url': self.debusine_url}}
        )

        self.config = ConfigHandler(directories=[self.config_temp_directory])

    async def tearDownAsync(self) -> None:
        """Asynchronous cleanup"""
        await super().tearDownAsync()
        if self.worker:
            await self.worker.close()

    def setup_valid_token(self):
        """Set a valid token in the test server and client configuration."""
        token = '6c931875627131b5135b7de3371c44'
        self.server_config.registered_token = token
        self.config.write_token(token)

    def setup_worker(self, config=None, connect=False):
        """Set a new worker to self.worker (with config or self.config)."""
        if config is None:
            config = self.config

        self.worker = Worker(stderr=self.stderr, config=config)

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
        self.assertEqual(self.stderr.getvalue(), text)

    @staticmethod
    def async_run(coroutine):
        """Run coroutine in an event loop"""
        loop = asyncio.get_event_loop()
        loop.run_until_complete(coroutine)

    def test_worker_init(self):
        """Init without any keyword"""
        config_handler_patcher = mock.patch(
            'debusine.worker._worker.ConfigHandler'
        )
        config_handler_mocked = config_handler_patcher.start()
        self.addCleanup(config_handler_patcher.stop)

        stdout = io.StringIO()
        stderr = io.StringIO()

        worker = Worker(stdout=stdout, stderr=stderr)

        # It Worker() created a ConfigHandler default object and set it
        # to Worker._config
        self.assertIsNotNone(worker._config)

        # Worker propagated the stdout and stderr into the ConfigHandler
        config_handler_mocked.assert_called_once_with(
            stdout=stdout, stderr=stderr
        )

        # Worker called ConfigHandler.validate_config_or_fail
        worker._config.validate_config_or_fail.assert_called()

    def test_set_config_handler(self):
        """worker.set_config_handler() sets the ConfigHandler"""
        old_config = MagicMock()
        worker = Worker(config=old_config)

        self.assertIs(worker._config, old_config)

        new_config = MagicMock()

        worker.set_config_handler(new_config)

        self.assertIs(worker._config, new_config)

        new_config.validate_config_or_fail.assert_called_once()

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
        self.assertIsNone(self.config.token)

        # Worker connects: it will create a token, send and save
        self.setup_worker(connect=True)

        # A token has been retrieved
        self.assertIsNotNone(self.config.token)

        registration_request = self.server_requests[-2]
        connect_request = self.server_requests[-1]

        self.assertEqual(registration_request.path, '/api/1.0/worker/register/')
        self.assertEqual(connect_request.path, '/ws/1.0/worker/connect/')

        # Server side received expected registration data
        self.assertEqual(
            registration_request.json_content,
            {'token': self.config.token, 'fqdn': socket.getfqdn()},
        )

    def test_registration_failure(self):
        """
        Worker client registration failure.

        The server returns 403, the client raises WorkerRegistrationError.
        """
        self.server_config.register_response_status_code = (
            HTTPForbidden.status_code
        )

        with self.assertRaisesSystemExit(3):
            self.setup_worker(connect=True)

        self.assert_stderr_equal(
            'Could not register. Server HTTP status code: 403\n'
            'Body:\nerror\nExiting...\n'
        )

    def test_connection_success(self):
        """Worker client connects successfully"""
        self.setup_valid_token()

        self.setup_worker(connect=True)

        self.assertEqual(
            self.server_latest_request.path, '/ws/1.0/worker/connect/'
        )
        self.assertTrue(self.server_latest_request.is_authenticated)

    def test_connection_failure(self):
        """Worker client cannot connect: invalid token"""
        self.registered_token = 'f924ba0099588bf6'

        self.config.write_token('e3c0284')

        self.setup_worker(connect=True)

        self.assertEqual(
            self.server_latest_request.path, '/ws/1.0/worker/connect/'
        )
        self.assertFalse(self.server_latest_request.is_authenticated)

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

        self.server_config.connect_response_body = {}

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
        with self.assertRaisesSystemExit(3):
            await self.worker.connect()

        self.assert_stderr_equal(
            'Could not register. Server HTTP status code: 0\n'
            'Body:\nNot available\nExiting...\n'
        )
        self.assertTrue(mock_post.called)

    def test_connection_rejected(self):
        """Worker tries to connect, server returns 500."""
        self.server_config.register_response_status_code = (
            HTTPInternalServerError.status_code
        )

        with self.assertRaisesSystemExit(3):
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
        self.assertEqual(self.stderr.getvalue().count('Error connecting:'), 3)

        # It's called three times: twice return None and once raises
        # and exception because side_effect=[None, None]
        self.assertEqual(mock_method.call_count, 3)

    def test_wait_before_reconnect(self):
        """Worker._wait_before_reconnect prints to stderr"""
        self.setup_worker(connect=True)

        self.worker._wait_before_reconnect(sleep=lambda x: None)  # noqa: U100

        self.assertRegex(
            self.stderr.getvalue(), r'Trying to reconnect in \d+ seconds\n'
        )

    @unittest_run_loop
    async def test_process_message_dynamic_metadata_request(self):
        """Worker receives a request to send the dynamic metadata and is sent"""
        tasks_metadata = {
            'sbuild:version': 1,
            'sbuild:chroots': 'chroot:unstable-amd64-sbuild',
        }

        patcher = mock.patch('debusine.tasks.Task.analyze_worker_all_tasks')
        mocked_function = patcher.start()
        mocked_function.return_value = tasks_metadata
        self.addCleanup(patcher.stop)

        self.setup_valid_token()
        self.server_config.connect_response_body = ServerConfig.RESPONSES[
            'request_dynamic_metadata'
        ]

        # No request to any URL...
        self.assertIsNone(self.server_latest_request)

        self.setup_worker()
        await self.worker.connect()

        # The server sends a 'request_dynamic_metadata' and the worker
        # sends the Worker._system_metadata() and Task.analyze_worker_all_tasks

        self.assertEqual(
            self.server_latest_request.path, '/api/1.0/worker/dynamic-metadata/'
        )

        self.assertTrue(self.server_latest_request.is_authenticated)

        # Worker sent Worker._system_metadata() and tasks_metadata
        self.assertEqual(
            self.server_latest_request.json_content,
            {**Worker._system_metadata(), **tasks_metadata},
        )

    async def receive_task_submit_result(self, execute_result, json_result):
        """Worker fetches the task and validates submitted JSON"""
        patcher = mock.patch.object(Sbuild, 'execute')
        mocked_execute = patcher.start()
        mocked_execute.return_value = execute_result
        self.addCleanup(patcher.stop)

        self.setup_valid_token()
        self.server_config.connect_response_body = ServerConfig.RESPONSES[
            'work_request_available'
        ]

        # No request to any URL...
        self.assertIsNone(self.server_latest_request)

        self.setup_worker()
        await self.worker.connect()

        # The WorkRequest is executed...
        self.assertEqual(mocked_execute.call_count, 1)

        self.assertRegex(
            self.server_latest_request.path,
            r'^/api/1.0/work-request/(\d+)/completed/$',
        )
        self.assertEqual(self.server_latest_request.method, 'PUT')
        self.assertEqual(
            self.server_latest_request.json_content, {'result': json_result}
        )

    @unittest_run_loop
    async def test_task_is_received_executed_submit_success(self):
        """Receive a task, execute it and submit success completion"""
        await self.receive_task_submit_result(True, 'success')

    @unittest_run_loop
    async def test_task_is_received_executed_submit_failure(self):
        """Receive a task, executes it (failure) and submits failure"""
        await self.receive_task_submit_result(False, 'failure')

    @unittest_run_loop
    async def test_print_no_work_request_available(self):
        """Worker logs 'No work request available'"""
        self.setup_valid_token()
        self.server_config.connect_response_body = ServerConfig.RESPONSES[
            'work_request_available'
        ]
        self.server_config.get_next_for_worker_success = False

        self.setup_worker()
        await self.worker.connect()

        self.assertEqual(self.stderr.getvalue(), 'No work request available\n')

    async def assert_execute_work_request_send_and_log_error(self, error_msg):
        """Assert error is sent to the server and logged"""
        self.setup_valid_token()
        self.server_config.connect_response_body = ServerConfig.RESPONSES[
            'work_request_available'
        ]

        self.setup_worker()
        await self.worker.connect()

        self.assertRegex(
            self.server_latest_request.path,
            r'/api/1.0/work-request/(\d+)/completed/',
        )
        self.assertEqual(self.server_latest_request.method, 'PUT')
        self.assertEqual(
            self.server_latest_request.json_content, {'result': 'error'}
        )
        self.assertEqual(self.stderr.getvalue(), error_msg)

    @unittest_run_loop
    async def test_task_configure_error_submit_error(self):
        """Sbuild.configure fails, Worker submits error"""
        patcher = mock.patch.object(Sbuild, 'configure')
        mocked_configure = patcher.start()
        mocked_configure.side_effect = TaskConfigError('Invalid schema')
        self.addCleanup(patcher.stop)

        await self.assert_execute_work_request_send_and_log_error(
            'Task: sbuild Error configure: Invalid schema\n'
        )

    @unittest_run_loop
    async def test_task_execution_error_submit_error(self):
        """Sbuild.execute raises TaskConfigError, Worker submits error"""
        patcher = mock.patch.object(Sbuild, 'execute')
        mocked_execute = patcher.start()
        mocked_execute.side_effect = TaskConfigError('No suitable schroot')
        self.addCleanup(patcher.stop)

        await self.assert_execute_work_request_send_and_log_error(
            'Task: sbuild Error execute: No suitable schroot\n'
        )

    def test_system_metadata(self):
        """Worker._system_metadata() return valid system metadata"""
        total_physical_memory = system_information.total_physical_memory()
        cpu_count = system_information.cpu_count()

        self.assertEqual(
            Worker._system_metadata(),
            {
                'system:cpu_count': cpu_count,
                'system:total_physical_memory': total_physical_memory,
            },
        )

    @unittest_run_loop
    async def test_process_message_invalid_msg(self):
        """Worker._process_message returns False."""
        msg = WSMessage(WSMsgType.TEXT, '{"text": "something"}', None)

        self.setup_worker()

        message_processed = await self.worker._process_message(msg)

        self.assertFalse(message_processed)

    @unittest_run_loop
    async def test_process_message_txt_without_msg_key(self):
        """Worker._process_message returns False for."""
        msg = WSMessage(WSMsgType.TEXT, '{"foo": "bar"}', None)
        self.setup_worker()

        message_processed = await self.worker._process_message(msg)

        self.assertFalse(message_processed)

    @unittest_run_loop
    async def test_process_message_non_text_type(self):
        """Worker._process_message returns False for non-text type."""
        msg = WSMessage(WSMsgType.PING, None, None)
        self.setup_worker()

        message_processed = await self.worker._process_message(msg)

        self.assertFalse(message_processed)

    @unittest_run_loop
    async def test_process_message_invalid_msg_type(self):
        """Worker._process_message return False for an invalid message type."""
        msg = 'Something not an instance of WMessage'

        self.setup_worker()

        message_processed = await self.worker._process_message(msg)

        self.assertFalse(message_processed)

        self.assert_stderr_equal(
            "Worker._process_message: unexpected type: <class 'str'> is not an "
            "instance of <class 'aiohttp.http_websocket.WSMessage'>\n"
        )

    @unittest_run_loop
    async def test_process_message_invalid_json(self):
        """Worker._process_message return False if the JSON is invalid."""
        msg = WSMessage(WSMsgType.TEXT, '{[', None)

        self.setup_worker()

        message_processed = await self.worker._process_message(msg)

        self.assertFalse(message_processed)

    @unittest_run_loop
    async def test_invalid_configuration_missing_debusine_url(self):
        """Worker() raises an exception: debusine_url is not in [General]."""
        config_temp_directory = self.create_temp_config_directory(
            {'General': {}}
        )
        config = ConfigHandler(
            directories=[config_temp_directory], stderr=self.stderr
        )

        with self.assertRaisesSystemExit(3):
            self.setup_worker(config)

        self.assert_stderr_equal(
            f'Missing required key "debusine-url" in General '
            f'section in the configuration file '
            f'({config.active_configuration_file})\n'
        )

    @unittest_run_loop
    async def test_invalid_configuration_missing_general_section(self):
        """Worker() raises an exception: [General] section is not available."""
        config_temp_directory = self.create_temp_config_directory({})
        config = ConfigHandler(
            directories=[config_temp_directory], stderr=self.stderr
        )

        with self.assertRaisesSystemExit(3):
            self.setup_worker(config)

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
        config_handler_patcher = mock.patch(
            'debusine.worker._worker.ConfigHandler'
        )
        config_handler_mocked = config_handler_patcher.start()
        self.addCleanup(config_handler_patcher.stop)

        with mock.patch("debusine.worker.__main__.Worker.main") as mocked_main:
            main([])
            mocked_main.assert_awaited_once()
            config_handler_mocked.assert_called()

    @unittest_run_loop
    async def test_make_http_request_raise_path_must_be_absolute(self):
        """Worker._make_http_request raise exception for relative paths"""
        self.setup_worker()

        with self.assertRaisesRegex(ValueError, 'Path must be absolute'):
            self.worker._make_http_request('PUT', 'api/endpoint')

    @unittest_run_loop
    async def test_make_http_request_raise_invalid_method(self):
        """Worker._make_http_request raise exception for unknown HTTP methods"""
        self.setup_worker()

        with self.assertRaisesRegex(
            ValueError, '^Method must be one of: PUT, POST, GET$'
        ):
            self.worker._make_http_request('connect', '/api/endpoint')

    async def setup_for_make_http_request(self):
        """Set up self.worker to be able to make HTTP requests"""
        self.setup_worker(self.config)

    async def assert_http_request(self, method, include_token):
        """
        Assert that Worker._make_http_request sends the data and token

        @method: HTTP method used for the test
        @include_token: includes the token in the headers or not
        """
        if include_token:
            self.setup_valid_token()

        await self.setup_for_make_http_request()

        path = '/collect_request_information/'

        if method != 'GET':
            data = {'key': 'data'}
        else:
            data = None
        await self.worker._make_http_request(method, path, json=data)

        # Token was included
        self.assertEqual(
            'token' in self.server_latest_request.headers, include_token
        )

        # HTTP method sent is the method received
        self.assertEqual(method, self.server_latest_request.method)

        # Data sent from the client is the data received in the server
        self.assertEqual(self.server_latest_request.json_content, data)

        # Path that the request was made is the path that it was received
        self.assertEqual(self.server_latest_request.path, path)

        # Avoid "ResourceWarning: Unclosed client session..." if a test
        # after this one set a new self.worker (and this one might get
        # destroyed without waiting for it)
        # (in other cases this is done in self.tearDownAsync() / Worker.main())
        await self.worker.close()

    @unittest_run_loop
    async def test_make_http_requests_with_token(self):
        """Worker._make_http_request makes the request with token"""
        for method in ('PUT', 'POST', 'GET'):
            with self.subTest(method=method):
                await self.assert_http_request(method, include_token=True)

    @unittest_run_loop
    async def test_make_http_request_without_token(self):
        """Worker._make_http_request makes the request without token"""
        for method in ('PUT', 'POST', 'GET'):
            with self.subTest(method=method):
                await self.assert_http_request(method, include_token=False)

    @unittest_run_loop
    async def test_make_http_request_get_with_data_raises_value_error(self):
        """_make_http_request raises ValueError if data passed in HTTP GET"""
        await self.setup_for_make_http_request()
        with self.assertRaisesRegex(
            ValueError, '^data not allowed in GET requests$'
        ):
            self.worker._make_http_request(
                'GET', path='/path/', data={'some_data': 'data'}
            )
