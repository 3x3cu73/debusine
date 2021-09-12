# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the management command of tokens application."""
import io
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase
from django.utils import timezone

import yaml

from debusine.db.models import Token, WorkRequest, Worker
from debusine.server.management.commands.remove_tokens import (
    Command as RemoveTokensCommand,
)
from debusine.server.management.commands.schedule_task import (
    Command as ScheduleTaskCommand,
)


def _call_command(*args, ignore_exit=False):
    stdout = io.StringIO()
    stderr = io.StringIO()

    try:
        call_command(*args, stdout=stdout, stderr=stderr)
    except SystemExit:
        if not ignore_exit:
            raise

    return stdout.getvalue(), stderr.getvalue()


class ScheduleTaskTests(TestCase):
    """Unit tests for the schedule_task command."""

    def setUp(self):
        """Configure test object"""
        self.patch_is_valid_task_name()

    def patch_is_valid_task_name(self, result=True):
        """Configure a mock for is_valid_task_name()"""
        function_path = (
            "debusine.server.management.commands.schedule_task."
            "is_valid_task_name"
        )
        patcher = mock.patch(function_path)
        mocked_function = patcher.start()
        mocked_function.return_value = result
        self.addCleanup(patcher.stop)

    def call_command(self, *args, **kwargs):
        """Execute the schedule_task command"""
        cmd = ScheduleTaskCommand()
        cmd.input_file = io.StringIO(kwargs.get("input_data", "{}"))
        return _call_command(
            cmd, *args, ignore_exit=kwargs.pop("ignore_exit", False)
        )

    def test_command_without_required_parameter(self):
        """Ensure we fail when we lack the task name"""
        with self.assertRaises(CommandError):
            self.call_command()

    def test_command_without_any_input(self):
        """The command should accept an empty input"""
        self.call_command("sample-command", input_data='')

    def test_command_stores_task_name(self):
        """Ensure the command stores the task name"""
        self.call_command('sample-command')

        work_request = WorkRequest.objects.first()
        self.assertEqual(work_request.task_name, 'sample-command')

    def test_command_stores_task_data(self):
        """Ensure the command stores the task data"""
        self.call_command('sample-command', input_data="hello: world\n")

        work_request = WorkRequest.objects.first()
        self.assertEqual(work_request.task_data, {"hello": "world"})

    def test_command_output_successful_case(self):
        """Ensure the command prints YAML output documenting result"""
        stdout, stderr = self.call_command('sample-command')

        data = yaml.safe_load(stdout)

        self.assertEqual(data["result"], "success")
        self.assertTrue(data["message"].startswith("Task registered on"))
        self.assertTrue(data["message"].endswith("with task_id 1."))
        self.assertEqual(data["task_id"], 1)

    def test_command_fails_with_unknown_task(self):
        """Should gracefully fail when given an unknown command"""
        self.patch_is_valid_task_name(result=False)

        stdout, stderr = self.call_command("unknown-command")

        data = yaml.safe_load(stdout)

        self.assertEqual(data["result"], "failure")
        self.assertTrue(
            data["message"].startswith("Task unknown-command is not known by ")
        )

    def test_command_invalid_yaml_input_exits_with_error_code_1(self):
        """Test submitting task with bad data"""
        with self.assertRaises(SystemExit) as cm:
            self.call_command('sample-command', input_data="{[")

        self.assertEqual(cm.exception.code, 1)

    def test_command_invalid_yaml_input_prints_failure_message(self):
        """Test submitting task with bad data"""
        stdout, stderr = self.call_command(
            'sample-command', input_data="{[", ignore_exit=True
        )

        data = yaml.safe_load(stdout)

        self.assertEqual(data["result"], "failure")
        self.assertTrue(
            data["message"].startswith("Input data is not valid YAML")
        )


class TokenCommandTests(TestCase):
    """Unit tests of the Token related commands."""

    def test_create_token(self):
        """create_token creates a new token and prints the key on stdout."""
        stdout, stderr = _call_command('create_token', 'james')

        token = Token.objects.first()

        self.assertEqual(stdout, f'{token.key}\n')

    def test_remove_tokens(self):
        """remove_tokens deletes the token and prints the deleted key."""
        token = Token.objects.create()

        stdout, stderr = _call_command(
            'remove_tokens', '--yes', '--token', token.key
        )

        self.assertEqual(Token.objects.filter(key=token.key).count(), 0)
        self.assertTrue(token.key in stdout)

    def test_remove_tokens_no_tokens(self):
        """remove_tokens returns exit code 1 and prints error message."""
        with self.assertRaises(CommandError):
            stdout, stderr = _call_command(
                'remove_tokens',
                '--token',
                '9deefd915ecd1009bf7598c1d4acf9a3bbfb8bd9e0c08b4bdc9',
            )

            self.assertEqual('There are no tokens to be removed\n', stderr)

    def test_remove_tokens_no_tokens_force(self):
        """remove_tokens returns exit code 0 and prints error message."""
        stdout, stderr = _call_command(
            'remove_tokens',
            '--force',
            '--token',
            '9deefd915ecd1009bf7598c1d4acf9a3bbfb8bd9e0c08b4bdc93d099b9a38aa2',
        )

        self.assertEqual('There are no tokens to be removed\n', stdout)

    def test_remove_tokens_confirmation(self):
        """remove_tokens doesn't delete the token (user does not confirm)."""
        token = Token.objects.create()

        cmd = RemoveTokensCommand()
        cmd.input_file = io.StringIO('N\n')

        _call_command(cmd, '--token', token.key)

        self.assertEqual(Token.objects.filter(key=token.key).count(), 1)

    def test_remove_tokens_confirmed(self):
        """remove_tokens delete the token (confirmed by the user)."""
        token = Token.objects.create()

        cmd = RemoveTokensCommand()
        cmd.input_file = io.StringIO('y\n')

        _call_command(cmd, '--token', token.key)

        self.assertEqual(Token.objects.filter(key=token.key).count(), 0)

    def test_list_tokens_no_filtering(self):
        """list_tokens print the token key."""
        token = Token.objects.create()

        stdout, stderr = _call_command('list_tokens')

        self.assertTrue(token.key in stdout)

    def test_list_tokens_filtered_by_owner(self):
        """list_tokens print the correct filtered owners."""
        token_john = Token.objects.create(owner='John')
        token_bev = Token.objects.create(owner='Bev')

        stdout, stderr = _call_command('list_tokens', '--owner', 'John')

        self.assertTrue(token_john.key in stdout)
        self.assertFalse(token_bev.key in stdout)


class ListWorkersCommandTests(TestCase):
    """Test for listing workers."""

    def test_list_workers_connected(self):
        """
        List worker command prints worker information.

        The worker is connected.
        """
        token = Token.objects.create()

        worker_1 = Worker.objects.create(
            name='recent-ping',
            registered_at=timezone.now(),
            connected_at=timezone.now(),
            token=token,
        )
        stdout, stderr = _call_command('list_workers')

        self.assertIn(worker_1.name, stdout)
        self.assertIn(worker_1.registered_at.isoformat(), stdout)
        self.assertIn(worker_1.connected_at.isoformat(), stdout)
        self.assertIn(token.key, stdout)
        self.assertIn('Number of workers: 1', stdout)

    def test_list_workers_not_connected(self):
        """
        List worker command prints worker information

        The worker is not connected.
        """
        token = Token.objects.create()

        worker_1 = Worker.objects.create(
            name='recent-ping', registered_at=timezone.now(), token=token
        )
        stdout, stderr = _call_command('list_workers')

        registered_at = worker_1.registered_at.isoformat()

        self.assertIn(worker_1.name, stdout)
        self.assertIn(registered_at, stdout)

        # Connected column has a "-"
        self.assertIn(registered_at + '  -', stdout)
        self.assertIn(token.key, stdout)
        self.assertIn('Number of workers: 1', stdout)
