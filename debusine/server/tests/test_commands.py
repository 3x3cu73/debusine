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
import os
import re
import tempfile
from unittest import mock
from unittest.mock import patch

from django.core.management import CommandError, call_command
from django.test import TestCase
from django.utils import timezone

import yaml

from debusine.db.models import Token, WorkRequest, Worker
from debusine.server.management.commands.edit_worker_metadata import (
    WorkerStaticMetadataEditor,
)
from debusine.server.management.commands.remove_tokens import (
    Command as RemoveTokensCommand,
)
from debusine.server.management.commands.schedule_task import (
    Command as ScheduleTaskCommand,
)


def _call_command(*args):
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = "command did not call sys.exit"

    try:
        call_command(*args, stdout=stdout, stderr=stderr)
    except SystemExit as exc:
        exit_code = exc.code

    return stdout.getvalue(), stderr.getvalue(), exit_code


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
        return _call_command(cmd, *args)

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
        stdout, stderr, _ = self.call_command('sample-command')

        data = yaml.safe_load(stdout)

        self.assertEqual(data["result"], "success")
        self.assertRegex(data["message"], '^Task registered on')
        tasks = WorkRequest.objects.all()
        self.assertEqual(tasks.count(), 1)
        self.assertRegex(data["message"], f"with task_id {tasks.first().pk}.$")
        self.assertEqual(data["task_id"], tasks.first().pk)

    def test_command_fails_with_unknown_task(self):
        """Should gracefully fail when given an unknown command"""
        self.patch_is_valid_task_name(result=False)

        stdout, _, exit_code = self.call_command("unknown-command")

        data = yaml.safe_load(stdout)

        self.assertEqual(exit_code, 2)
        self.assertEqual(data["result"], "failure")
        self.assertRegex(
            data["message"], "^Task unknown-command is not known by "
        )

    def test_command_invalid_yaml(self):
        """Test submitting task with bad input data"""
        stdout, _, exit_code = self.call_command(
            'sample-command', input_data="{["
        )

        data = yaml.safe_load(stdout)

        self.assertEqual(exit_code, 3)
        self.assertEqual(data["result"], "failure")
        self.assertRegex(data["message"], "^Input data is not valid YAML")


class TokenCommandTests(TestCase):
    """Unit tests of the Token related commands."""

    def test_create_token(self):
        """create_token creates a new token and prints the key on stdout."""
        stdout, stderr, _ = _call_command('create_token', 'james')

        token = Token.objects.first()

        self.assertEqual(stdout, f'{token.key}\n')

    def test_remove_tokens(self):
        """remove_tokens deletes the token and prints the deleted key."""
        token = Token.objects.create()

        stdout, stderr, _ = _call_command(
            'remove_tokens', '--yes', '--token', token.key
        )

        self.assertEqual(Token.objects.filter(key=token.key).count(), 0)
        self.assertIn(token.key, stdout)

    def test_remove_tokens_no_tokens(self):
        """remove_tokens returns exit code 1 and prints error message."""
        with self.assertRaises(CommandError) as cm:
            stdout, stderr, _ = _call_command(
                'remove_tokens',
                '--token',
                '9deefd915ecd1009bf7598c1d4acf9a3bbfb8bd9e0c08b4bdc9',
            )

        self.assertEqual(
            cm.exception.args[0], 'There are no tokens to be removed'
        )
        self.assertEqual(cm.exception.returncode, 1)

    def test_remove_tokens_no_tokens_force(self):
        """remove_tokens returns exit code 0 and prints error message."""
        stdout, stderr, _ = _call_command(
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

        stdout, stderr, _ = _call_command('list_tokens')

        self.assertIn(token.key, stdout)

    def test_list_tokens_filtered_by_owner(self):
        """list_tokens print the correct filtered owners."""
        token_john = Token.objects.create(owner='John')
        token_bev = Token.objects.create(owner='Bev')

        stdout, stderr, _ = _call_command('list_tokens', '--owner', 'John')

        self.assertIn(token_john.key, stdout)
        self.assertNotIn(token_bev.key, stdout)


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
        stdout, stderr, _ = _call_command('list_workers')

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
        stdout, stderr, _ = _call_command('list_workers')

        registered_at = worker_1.registered_at.isoformat()

        self.assertIn(worker_1.name, stdout)
        self.assertIn(registered_at, stdout)

        # Connected column has a "-"
        self.assertIn(registered_at + '  -', stdout)
        self.assertIn(token.key, stdout)
        self.assertIn('Number of workers: 1', stdout)


class EditWorkerMetadataTests(TestCase):
    """Test for edit worker metadata command."""

    def setUp(self):
        """Create a default Token and Worker."""
        self._token = Token.objects.create()
        self._worker = Worker.objects.create(
            name='worker-01.lan',
            token=self._token,
            registered_at=timezone.now(),
        )

    def test_set_worker_metadata(self):
        """Set the worker metadata from the YAML file."""
        with tempfile.NamedTemporaryFile(suffix='.yml') as static_metadata_file:
            static_metadata_file.write(
                b'sbuild:\n  architectures:\n    - amd64\n    - i386\n'
                b'  distributions:\n    - jessie\n    - stretch'
            )
            static_metadata_file.seek(0)

            _call_command(
                'edit_worker_metadata',
                '--set',
                static_metadata_file.name,
                self._worker.name,
            )

            self._worker.refresh_from_db()

            self.assertDictEqual(
                self._worker.static_metadata,
                {
                    'sbuild': {
                        'architectures': ['amd64', 'i386'],
                        'distributions': ['jessie', 'stretch'],
                    }
                },
            )

    def test_set_worker_metadata_worker_does_not_exist(self):
        """Error message in stderr if the worker name does not exist."""
        worker_name = 'name-of-the-worker-does-not-exist.lan'

        stdout, stderr, exit_code = _call_command(
            'edit_worker_metadata',
            '--set',
            '/tmp/some_file_not_accessed_because_worker_does_not_exist.yaml',
            worker_name,
        )

        self.assertEqual(
            stderr,
            f"Error: worker '{worker_name}' is not registered\n"
            f"Use the command 'list_workers' to list the "
            f"existing workers\n",
        )
        self.assertEqual(exit_code, 2)

    def test_set_worker_metadata_file_not_found(self):
        """Error message stderr if the YAML file is not found."""
        file_path = '/tmp/does_not_exist_file.yaml'

        stdout, stderr, exit_code = _call_command(
            'edit_worker_metadata', '--set', file_path, self._worker.name
        )

        self.assertEqual(
            stderr,
            f"Error: cannot open worker configuration "
            f"file '{file_path}': [Errno 2] No such file or "
            f"directory: '/tmp/does_not_exist_file.yaml'\n",
        )
        self.assertEqual(exit_code, 3)

    def test_set_worker_metadata_cannot_open_file(self):
        """Error message stderr if the YAML file cannot be opened."""
        with tempfile.TemporaryDirectory() as temp_directory:
            stdout, stderr, exit_code = _call_command(
                'edit_worker_metadata',
                '--set',
                temp_directory,
                self._worker.name,
            )

        self.assertEqual(
            stderr,
            f"Error: cannot open worker configuration file '{temp_directory}': "
            f"[Errno 21] Is a directory: '{temp_directory}'\n",
        )
        self.assertEqual(exit_code, 3)

    def test_set_worker_metadata_file_is_invalid(self):
        """Error message stderr if the YAML file is not found."""
        with tempfile.NamedTemporaryFile(suffix='.yml') as static_metadata_file:
            static_metadata_file.write(b'a\nb:')
            static_metadata_file.seek(0)

            stdout, stderr, exit_code = _call_command(
                'edit_worker_metadata',
                '--set',
                static_metadata_file.name,
                self._worker.name,
            )

        self.assertRegex(
            stderr, 'Invalid YAML: mapping values are not allowed here.*'
        )
        self.assertEqual(exit_code, 4)

    def test_edit_interactive_worker_valid_yaml(self):
        """Editor changes the contents of Worker's YAML metadata."""
        stdout = io.StringIO()
        stderr = io.StringIO()

        worker_editor = WorkerStaticMetadataEditor(
            self._worker, yaml_file=None, stdout=stdout, stderr=stderr
        )

        def _set_valid_file_contents(file_path):
            with open(file_path, 'w') as file:
                file.write('distributions:\n - buster\n - bullseye')

        with patch.object(
            worker_editor, '_open_editor', new=_set_valid_file_contents
        ):
            worker_editor.edit()

        self._worker.refresh_from_db()

        self.assertDictEqual(
            self._worker.static_metadata,
            {'distributions': ['buster', 'bullseye']},
        )

        self.assertEqual(
            stdout.getvalue(), 'debusine: metadata set for worker-01.lan'
        )
        self.assertEqual(stderr.getvalue(), '')

    def test_edit_worker_metadata_not_dictionary(self):
        """Return error when the metadata file is a string."""
        with tempfile.NamedTemporaryFile(suffix='.yml') as static_metadata_file:
            static_metadata_file.write(b'bullseye')

            static_metadata_file.seek(0)

            stdout, stderr, exit_code = _call_command(
                'edit_worker_metadata',
                '--set',
                static_metadata_file.name,
                self._worker.name,
            )

            self.assertEqual(
                stderr, 'Worker metadata must be a dictionary or empty\n'
            )
            self.assertEqual(exit_code, 4)

    def test_edit_interactive_worker_invalid_yaml(self):
        """
        Editor changes the contents of Worker's static data to invalid YAML.

        Then it aborts the editing.
        """
        stdout = io.StringIO()
        stderr = io.StringIO()

        self._worker.static_metadata = {'distributions': ['potato']}
        self._worker.save()

        worker_editor = WorkerStaticMetadataEditor(
            self._worker, yaml_file=None, stdout=stdout, stderr=stderr
        )

        def _set_invalid_file_contents(file_path):
            with open(file_path, 'w') as file:
                file.write('"')

        with patch.object(
            worker_editor, '_open_editor', new=_set_invalid_file_contents
        ), patch.object(worker_editor, '_input', return_value='n'):
            worker_editor.edit()

        self._worker.refresh_from_db()

        self.assertDictEqual(
            self._worker.static_metadata, {'distributions': ['potato']}
        )

        stdout = stdout.getvalue()
        stderr = stderr.getvalue()

        self.assertRegex(
            stdout,
            r'Do you want to retry the same edit\? \(y/n\)\n'
            r'debusine: edits left in (.+?)\.yaml',
        )

        self.assertRegex(
            stderr, 'Invalid YAML: while scanning a quoted scalar.*'
        )

        # Check contents of the file
        m = re.search(r'debusine: edits left in (.+?\.yaml)$', stdout)
        edits_left_file_path = m.group(1)

        self.assertTrue(os.path.exists(edits_left_file_path))
        with open(edits_left_file_path) as fd:
            self.assertEqual(fd.read(), '"')

        os.remove(edits_left_file_path)

    def test_edit_interactive_worker_empty_yaml(self):
        """Editor sets the contents of Worker's YAML to an empty file."""
        stdout = io.StringIO()
        stderr = io.StringIO()

        worker_editor = WorkerStaticMetadataEditor(
            self._worker, yaml_file=None, stdout=stdout, stderr=stderr
        )

        def _set_empty_yaml(file_path):
            with open(file_path, 'w') as file:
                file.write('')

        def _assert_not_called():
            self.fail("should not have been called")  # pragma: no cover

        with patch.object(
            worker_editor, '_open_editor', new=_set_empty_yaml
        ), patch.object(worker_editor, '_input', new=_assert_not_called):
            worker_editor.edit()

        self._worker.refresh_from_db()
        self.assertDictEqual(self._worker.static_metadata, {})

    def test_edit_interactive_worker_invalid_then_valid_yaml(self):
        """
        Editor changes the contents of Worker's static data to invalid YAML.

        Then it fixes the YAML file.
        """
        self._worker.static_metadata = {'distributions': ['potato']}
        self._worker.save()

        stdout = io.StringIO()
        stderr = io.StringIO()

        worker_editor = WorkerStaticMetadataEditor(
            self._worker, yaml_file=None, stdout=stdout, stderr=stderr
        )

        def _verify_and_edit(file_path):
            """Write YAML into @param file_path.

            First time called writes invalid YAML, the second time correct YAML.
            """
            execution_count = (
                getattr(_verify_and_edit, '_execution_count', 0) + 1
            )

            if execution_count == 1:
                setattr(_verify_and_edit, '_executed', True)
                with open(file_path) as file:
                    self.assertEqual(file.read(), 'distributions:\n- potato\n')
                contents = '&'  # Invalid YAML
            else:
                with open(file_path) as file:
                    self.assertEqual(file.read(), '&')

                contents = 'distributions:\n - bookworm'

            with open(file_path, 'w') as file:
                file.write(contents)

            setattr(_verify_and_edit, '_execution_count', execution_count)

        with patch.object(
            worker_editor, '_open_editor', new=_verify_and_edit
        ), patch.object(worker_editor, '_input', return_value='y'):
            worker_editor.edit()

        self._worker.refresh_from_db()

        self.assertDictEqual(
            self._worker.static_metadata, {'distributions': ['bookworm']}
        )

        stdout = stdout.getvalue()
        stderr = stderr.getvalue()

        self.assertRegex(stderr, 'Invalid YAML: while scanning an anchor.*')

        self.assertEqual(
            'Do you want to retry the same edit? (y/n)\n'
            'debusine: metadata set for worker-01.lan',
            stdout,
        )
