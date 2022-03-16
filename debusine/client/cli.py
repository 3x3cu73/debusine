# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine command line interface."""

import argparse
import sys

import yaml

from debusine.client import exceptions
from debusine.client.config import ConfigHandler
from debusine.client.debusine import Debusine


class Cli:
    """Entry point for the command line debusine client (use Cli.parse())"""

    def __init__(self, argv, stdout=sys.stdout, stderr=sys.stderr):
        """Initialize object"""
        self._argv = argv
        self._stdout = stdout
        self._stderr = stderr

    def _parse_args(self):
        """Parse argv and store results in self.args"""
        parser = argparse.ArgumentParser(
            prog='debusine',
            description='Command line interface to interact with a debusine '
            'server.',
            formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        )

        parser.add_argument(
            '--server',
            help='Set server to be used (use configuration file default '
            'it not specified)',
        )

        parser.add_argument(
            '--config-file',
            default=ConfigHandler.DEFAULT_CONFIG_FILE_PATH,
            help='Config file path',
        )

        subparsers = parser.add_subparsers(
            help='Sub command', dest='sub-command', required=True
        )
        work_request_status = subparsers.add_parser(
            'work-request-status',
            help='Print the status of a work request',
        )
        work_request_status.add_argument(
            'work_request_id',
            type=int,
            help='Work request id to show the status',
        )
        self.args = parser.parse_args(self._argv)

    def _build_debusine_object(self):
        """Return the debusine object matching the command line parameters"""
        configuration = ConfigHandler(
            server_name=self.args.server,
            config_file_path=self.args.config_file,
        )

        server_configuration = configuration.server_configuration()
        return Debusine(
            api_url=server_configuration['url'],
            api_token=server_configuration['token'],
        )

    def execute(self):
        """Execute the command requested by the user"""
        self._parse_args()
        debusine = self._build_debusine_object()

        sub_command = getattr(self.args, 'sub-command')

        if sub_command == 'work-request-status':
            self._print_work_request_status(debusine, self.args.work_request_id)
        else:  # pragma: no cover
            pass  # Can never be reached

    def _print_yaml(self, dictionary):
        """Print dictionary to stdout as yaml"""
        output = yaml.safe_dump(dictionary)
        self._stdout.write(output)

    def _fail(self, message, *, exit_code):
        print(message, file=self._stderr)
        raise SystemExit(exit_code)

    def _print_work_request_status(self, debusine, work_request_id):
        """Print the task status for work_request_id"""
        result = self._api_call_or_fail(
            debusine.work_request_status, work_request_id
        )
        self._print_yaml(result.asdict())

    def _api_call_or_fail(self, method, *args, **kwargs):
        """Call method with args and kwargs

        :raises: exceptions.NotFoundError: server returned 404
        :raises: UnexpectedResponseError: e.g. invalid JSON
        :raises: ClientConnectionError: e.g. cannot connect to the server
        """
        try:
            result = method(*args, **kwargs)
        except exceptions.NotFoundError as e:
            self._fail(e, exit_code=4)
        except exceptions.UnexpectedResponseError as e:
            self._fail(e, exit_code=5)
        except exceptions.ClientConnectionError as client_error:
            self._fail(
                f'Error connecting to debusine: {client_error}', exit_code=6
            )

        return result
