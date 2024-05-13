# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the management command delete_workspace."""

import io

from django.core.management import CommandError
from django.test import TestCase

from debusine.db.models import Workspace
from debusine.server.management.commands.tests import call_command
from debusine.test import TestHelpersMixin


class DeleteWorkspaceCommandTests(TestHelpersMixin, TestCase):
    """Tests for the delete_workspace command."""

    def create_test_workspace(self):
        """Create a test workspace."""
        workspace = Workspace.objects.create_with_name(name="Test")
        # TODO: add all possible kind of elements to the workspace, to make
        # sure deletion catches them
        return workspace

    def test_delete_missing_workspace(self):
        """Workspace does not exist."""
        with self.assertRaisesRegex(
            CommandError, r"^Workspace Test does not exist$"
        ) as exc:
            call_command(
                'delete_workspace',
                'Test',
            )
        self.assertEqual(exc.exception.returncode, 3)

        with self.assertRaisesRegex(
            CommandError, r"^Workspace Test does not exist$"
        ) as exc:
            call_command(
                'delete_workspace',
                '--yes',
                'Test',
            )
        self.assertEqual(exc.exception.returncode, 3)

        stdout, stderr, _ = call_command(
            'delete_workspace',
            '--force',
            'Test',
        )
        self.assertEqual('', stdout)

        stdout, stderr, _ = call_command(
            'delete_workspace',
            '--force',
            "--yes",
            'Test',
        )
        self.assertEqual('', stdout)

    def test_delete_workspace(self):
        """Delete an existing workspace."""
        workspace = self.create_test_workspace()

        stdout, stderr, _ = call_command(
            'delete_workspace',
            "--yes",
            'Test',
        )
        self.assertEqual('', stdout)

        with self.assertRaises(Workspace.DoesNotExist):
            Workspace.objects.get(id=workspace.id)

        with self.assertRaises(Workspace.DoesNotExist):
            Workspace.objects.get(name="Test")

    def test_delete_workspace_confirmation(self):
        """delete_workspace doesn't delete (user does not confirm)."""
        workspace = self.create_test_workspace()

        call_command("delete_workspace", "Test", stdin=io.StringIO("N\n"))
        self.assertQuerysetEqual(
            Workspace.objects.filter(name="Test"), [workspace]
        )

        call_command("delete_workspace", "Test", stdin=io.StringIO("\n"))
        self.assertQuerysetEqual(
            Workspace.objects.filter(name="Test"), [workspace]
        )
