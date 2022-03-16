#  Copyright 2022 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.

"""Tests for the debusine Cli class."""
import contextlib
import io
import os
import unittest
from unittest import mock

import yaml

from debusine.client import exceptions
from debusine.client.cli import Cli
from debusine.client.config import ConfigHandler
from debusine.client.debusine import Debusine
from debusine.client.exceptions import NotFoundError
from debusine.client.models import WorkRequest
from debusine.test import TestHelpersMixin


class CliTests(TestHelpersMixin, unittest.TestCase):
    """Tests for the debusine command line interface"""

    def setUp(self):
        """Configure test object"""
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()

        self.debian_server = {
            'url': 'https://debusine.debian.org',
            'token': 'token-for-debian',
        }
        self.kali_server = {
            'url': 'https://debusine.kali.org',
            'token': 'token-for-kali',
        }

    def create_cli(self, argv):
        """Return a Cli object using argv, self.stdout and self.stderr"""
        return Cli(argv, self.stdout, self.stderr)

    def create_config_file(self):
        """Write a config file and returns the path"""
        config_directory = self.create_temp_config_directory(
            {
                'General': {'default-server': 'debian'},
                'server:debian': self.debian_server,
                'server:kali': self.kali_server,
            }
        )

        return os.path.join(config_directory, 'config.ini')

    def test_client_without_parameters(self):
        """
        Executing the client without any parameter returns an error

        At least one subcommands is required. argparse prints help
        and exit
        """
        cli = self.create_cli([])
        stderr = io.StringIO()

        with contextlib.redirect_stderr(stderr):
            with self.assertRaisesRegex(SystemExit, '2'):
                # Argparse prints help and exits with exit_code=2
                cli.execute()

        self.assertTrue(len(stderr.getvalue()) > 80)

    def test_client_help_include_default_setting(self):
        """Cli.execute() help include ConfigHandler.DEFAULT_CONFIG_FILE_PATH"""
        stdout = io.StringIO()

        cli = self.create_cli(['--help'])

        with contextlib.redirect_stdout(stdout):
            with self.assertRaisesRegex(SystemExit, '0'):
                # Argparse prints help and exits with exit_code=2
                cli.execute()

        self.assertIn(
            str(ConfigHandler.DEFAULT_CONFIG_FILE_PATH), stdout.getvalue()
        )

    def assert_client_object_use_specific_server(self, args, server_config):
        """Assert that Cli uses Debusine with the correct endpoint"""
        config_file_path = self.create_config_file()

        cli = self.create_cli(['--config', config_file_path] + args)

        cli._parse_args()

        debusine = cli._build_debusine_object()

        self.assertEqual(debusine.api_url, server_config['url'])
        self.assertEqual(debusine.api_token, server_config['token'])

    def test_use_default_server(self):
        """Ensure debusine object uses the default server"""
        self.assert_client_object_use_specific_server(
            ['work-request-status', '10'], self.debian_server
        )

    def test_use_explicit_server(self):
        """Ensure debusine object uses the Kali server when requested"""
        self.assert_client_object_use_specific_server(
            ['--server', 'kali', 'work-request-status', '10'], self.kali_server
        )

    def test_work_request_status_success(self):
        """Cli use Debusine to fetch a WorkRequest and prints it to stdout"""
        patcher = mock.patch.object(Debusine, 'work_request_status')
        mocked_task_status = patcher.start()
        work_request_config = {
            'id': 10,
            'status': 'running',
            'task_name': 'sbuild',
            'task_data': {'architecture': 'amd64'},
        }
        mocked_task_status.return_value = WorkRequest(**work_request_config)
        self.addCleanup(patcher.stop)

        config_file_path = self.create_config_file()

        cli = self.create_cli(
            ['--config', config_file_path, 'work-request-status', '10']
        )

        cli.execute()

        parsed_output = yaml.safe_load(self.stdout.getvalue())
        self.assertDictContainsSubset(parsed_output, work_request_config)

    def test_api_call_or_fail_not_found(self):
        """_api_call_or_fail print error message for not found"""
        cli = self.create_cli([])

        def raiseNotFound():
            raise NotFoundError('Not found')

        with self.assertRaisesRegex(SystemExit, '4'):
            cli._api_call_or_fail(raiseNotFound)

        self.assertEqual(self.stderr.getvalue(), 'Not found\n')

    def test_api_call_or_fail_unexpected_error(self):
        """_api_call_or_fail print error message for not found"""
        cli = self.create_cli([])

        def raiseUnexpectedResponseError():
            raise exceptions.UnexpectedResponseError('Not available')

        with self.assertRaisesRegex(SystemExit, '5'):
            cli._api_call_or_fail(raiseUnexpectedResponseError)

        self.assertEqual(
            self.stderr.getvalue(),
            'Not available\n',
        )

    def test_api_call_or_fail_client_connection_error(self):
        """
        _api_call_or_fail print error message

        ClientConnectionError was raised
        """
        cli = self.create_cli([])

        def raiseClientConnectionError():
            raise exceptions.ClientConnectionError('Connection refused')

        with self.assertRaisesRegex(SystemExit, '6'):
            cli._api_call_or_fail(raiseClientConnectionError)

        self.assertEqual(
            self.stderr.getvalue(),
            'Error connecting to debusine: Connection refused\n',
        )

    def test_api_call_or_fail_success(self):
        """
        _api_call_or_fail print error message

        ClientConnectionError was raised
        """
        cli = self.create_cli([])

        data = cli._api_call_or_fail(lambda: 'some data from the server')

        self.assertEqual(data, 'some data from the server')
