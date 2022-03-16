#!/usr/bin/env python3

# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""
Worker client: connects to debusine server.

Overview
--------
* Registration (needed only once per worker): If the worker doesn't have a
  token: it will generate it and register with the server
  (HTTP POST to ``/api/1.0/worker/register``)
* The client will use this token to connect to the server (WebSocket to
  ``/ws/1.0/worker/connect``)

Flow
----

  #. The worker is executed and chooses ``~/.config/debusine/worker``
     (if it exists) or ``/etc/debusine/worker``. It reads the file
     ``config.ini`` from the directory and if it already exists the file
     ``token``.
  #. If there isn't a token the worker generates one (using
     :py:func:`secrets.token_hex`) and registers it to the Debusine server
     via HTTP POST to `/api/1.0/worker/register` sending the generated token
     and the worker's FQDN. The token is saved to the ``token`` file in the
     chosen config directory.
  #. The server will create a new Token and Worker in the DB via the models.
     They wouldn't be used until manual validation.
  #. The client can then connect using WebSockets to ``/ws/1.0/worker/connect``
     to wait for commands to execute.

Objects documentation
---------------------

"""
import configparser
import json
import random
import secrets
import socket
import sys
import time

import aiohttp
from aiohttp import WSMessage, WSMsgType
from aiohttp.web_exceptions import HTTPCreated, HTTPOk

from debusine.tasks import Task, TaskConfigError
from debusine.tasks import sbuild  # noqa: F401

from . import system_information
from .config import ConfigHandler


class Worker:
    """Worker class: waits for commands from the debusine server."""

    def __init__(self, *, stdout=sys.stdout, stderr=sys.stderr):
        """Initialize Worker, load config."""
        self._config = None
        self._configuration_loaded = False
        self._stdout = stdout
        self._stderr = stderr
        self._connected = False
        self._aiohttp_client_session = None

    def set_config_handler(self, config: ConfigHandler):
        """Override the default ConfigHandler"""
        self._config = config

    def _ensure_load_config(self):
        if self._configuration_loaded:
            return

        if self._config is None:  # pragma: no cover
            self._config = ConfigHandler()

        self._debusine_http_url = self._get_config_general_debusine_url()
        self._token = self._config.read_token()

        self._configuration_loaded = True

    def _ensure_has_session(self):
        if self._aiohttp_client_session is None:
            self._aiohttp_client_session = aiohttp.ClientSession()

    async def main(self):
        """Run the worker"""
        await self.connect()
        await self.close()

    async def close(self):
        """Close the AioHTTP session"""
        if self._aiohttp_client_session is not None:
            await self._aiohttp_client_session.close()

    def _get_config_general_debusine_url(self):
        """
        Return self.config['General']['debusine-url'] or raise exception.

        The exception raised is WorkerConfigurationError.
        """
        try:
            url = self._config.get("General", "debusine-url")
        except configparser.NoSectionError:
            self._fail(
                f'Missing required section "General" in the configuration file '
                f'({self._config.active_configuration_file})',
                exit_code=2,
            )
        except configparser.NoOptionError:
            self._fail(
                f'Missing required key "debusine-url" in General section '
                f'in the configuration file '
                f'({self._config.active_configuration_file})',
                exit_code=2,
            )

        return url

    def _log_server_error(self, status_code, body):
        print(
            f'Could not register. Server HTTP status code: {status_code}\n'
            f'Body:\n'
            f'{body}',
            file=self._stderr,
        )

    def _log_error(self, *args):
        print(*args, file=self._stderr)

    def _make_http_request(self, method, path, *args, **kwargs):
        """
        Make an HTTP request to the debusine server

        Include the token if available in self._token
        """
        self._ensure_has_session()

        method_to_func = {
            'PUT': self._aiohttp_client_session.put,
            'POST': self._aiohttp_client_session.post,
            'GET': self._aiohttp_client_session.get,
        }

        if method not in method_to_func:
            allowed_methods = ", ".join(method_to_func.keys())
            raise ValueError(f'Method must be one of: {allowed_methods}')

        if method == 'GET' and 'data' in kwargs:
            raise ValueError('data not allowed in GET requests')

        if not path.startswith('/'):
            raise ValueError('Path must be absolute')

        headers = kwargs.pop('headers', {})

        if self._token is not None:
            headers['token'] = self._token

        url = f'{self._debusine_http_url}{path}'

        return method_to_func[method](url, *args, **kwargs, headers=headers)

    def _get(self, path, *args, **kwargs):
        return self._make_http_request('GET', path, *args, **kwargs)

    def _post(self, path, *args, **kwargs):
        return self._make_http_request('POST', path, *args, **kwargs)

    def _put(self, path, *args, **kwargs):
        return self._make_http_request('PUT', path, *args, **kwargs)

    async def _register(self):
        """
        Create a token, registers it to debusine, saves it locally.

        The worker will not receive any tasks until the debusine admin
        has approved the token.
        """
        token = secrets.token_hex(32)

        register_path = '/api/1.0/worker/register/'

        data = {'token': token, 'fqdn': socket.getfqdn()}

        try:
            response = await self._post(register_path, json=data)
        except aiohttp.client_exceptions.ClientResponseError as err:
            self._log_server_error(err.status, 'Not available')
            return False

        status, body = (
            response.status,
            (await response.content.read()).decode('utf-8'),
        )

        if status == HTTPCreated.status_code:
            self._config.write_token(token)
            self._token = token
            return True
        else:
            self._log_server_error(status, body)
            return False

    async def connect(self):
        """Connect (registering if needed) to the debusine server.

        Uses the URL for debusine server from the configuration file.
        """
        self._ensure_load_config()
        self._ensure_has_session()

        if not self._token:
            result = await self._register()
            if result is False:
                self._fail('Exiting...', exit_code=7)

        debusine_ws_url = self._debusine_http_url.replace('http', 'ws', 1)
        worker_connect_ws_url = f'{debusine_ws_url}/ws/1.0/worker/connect/'

        async def _do_wait_for_messages():
            """Connect to the server and waits for commands."""
            headers = {'token': self._token}

            while True:
                try:
                    async with self._aiohttp_client_session.ws_connect(
                        worker_connect_ws_url, headers=headers
                    ) as ws:
                        async for msg in ws:  # pragma: no branch
                            msg: WSMessage
                            await self._process_message(msg)

                        return True
                except (
                    aiohttp.client_exceptions.ClientConnectorError,
                    aiohttp.client_exceptions.WSServerHandshakeError,
                ) as e:
                    print('Error connecting:', e, file=self._stderr)
                    self._wait_before_reconnect()
                except ConnectionResetError:
                    print(
                        'ConnectionResetError, will reconnect',
                        file=self._stderr,
                    )
                    self._wait_before_reconnect()

        await _do_wait_for_messages()

    def _wait_before_reconnect(self, sleep=time.sleep):
        wait_time = random.randint(1, 6)
        print(f'Trying to reconnect in {wait_time} seconds', file=self._stderr)
        sleep(wait_time)

    def _fail(self, message, *, exit_code):
        self._stderr.write(message + '\n')
        raise SystemExit(exit_code)

    async def _process_message(self, msg):
        """
        Process messages pushed by the debusine server to the client.

        Return True for processed messages; False for non-processed messages
         and it logs the reason.
        """
        if not isinstance(msg, aiohttp.http_websocket.WSMessage):
            print(
                'Worker._process_message: unexpected type:',
                type(msg),
                'is not an instance of',
                aiohttp.http_websocket.WSMessage,
                file=self._stderr,
            )
            return False

        if msg.type == WSMsgType.TEXT:
            try:
                msg_content = json.loads(msg.data)
            except json.JSONDecodeError as e:
                print(
                    'Worker._process_message: JSONDecodeError on a message '
                    'received from the server: Received: "%s" Error: "%s"',
                    (msg.data, e),
                    file=self._stderr,
                )
                return False

            if 'msg' in msg_content:
                if msg_content['msg'] == 'connected':
                    self._connected = True
                    return True
                elif msg_content['msg'] == 'request_dynamic_metadata':
                    await self._send_dynamic_metadata()
                elif msg_content['msg'] == 'work_request_available':
                    work_request = await self._request_work_request()
                    if work_request:
                        await self._execute_work_request_and_submit_result(
                            work_request
                        )
                    else:
                        print('No work request available', file=self._stderr)

                else:
                    print(
                        'Worker._process_message: invalid msg_content received '
                        'from the server:',
                        file=self._stderr,
                    )
                    print(msg_content['msg'], file=self._stderr)
            else:
                print('Could not connect. Server sent:', file=self._stderr)
                print(msg_content, file=self._stderr)

        return False

    async def _request_work_request(self):
        """Request a work request and returns it"""
        work_request = await self._get(
            '/api/1.0/work-request/get-next-for-worker/'
        )

        if work_request.status == HTTPOk.status_code:
            # TODO: use ApiObject (and error control)
            work_request = await work_request.json()
            return work_request
        else:
            return None

    @staticmethod
    def _system_metadata():
        """Return system metadata such as CPU count or physical memory"""
        cpu_count = system_information.cpu_count()
        total_physical_memory = system_information.total_physical_memory()

        data = {
            'system:cpu_count': cpu_count,
            'system:total_physical_memory': total_physical_memory,
        }
        return data

    async def _send_dynamic_metadata(self):
        dynamic_metadata_path = '/api/1.0/worker/dynamic-metadata/'

        metadata = {}
        metadata.update(self._system_metadata())
        metadata.update(Task.analyze_worker_all_tasks())

        response = await self._put(dynamic_metadata_path, json=metadata)

        print(
            f'Sent dynamic_metadata (response: {response.status}. '
            f'Dynamic metadata: {metadata}',
            file=self._stderr,
        )

    async def _execute_work_request_and_submit_result(self, work_request):
        update_work_request_as_completed_path = (
            f'/api/1.0/work-request/{work_request["id"]}/completed/'
        )

        task = Task.class_from_name(work_request['task_name'])()
        try:
            task.configure(work_request['task_data'])
        except TaskConfigError as error:
            self._log_error('Task:', task.name, 'Error configure:', error)
            body = {'result': 'error'}
            await self._put(update_work_request_as_completed_path, json=body)
            return

        try:
            success = task.execute()
            result = 'success' if success else 'failure'
        except TaskConfigError as error:
            self._log_error('Task:', task.name, 'Error execute:', error)
            result = 'error'

        body = {'result': result}
        await self._put(update_work_request_as_completed_path, json=body)
