# Copyright 2021-2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the management command delete_tokens."""


import io

from django.core.management import CommandError
from django.test import TestCase

from debusine.db.models import Token
from debusine.server.management.commands.delete_tokens import (
    Command as DeleteTokensCommand,
)
from debusine.server.tests.commands import call_command
from debusine.test import TestHelpersMixin


class DeleteTokensCommandTests(TestHelpersMixin, TestCase):
    """Tests for the delete_tokens command."""

    def test_delete_tokens(self):
        """delete_tokens deletes the token and prints the deleted key."""
        token = Token.objects.create()

        stdout, stderr, _ = call_command(
            'delete_tokens', '--yes', '--token', token.key
        )

        self.assertEqual(Token.objects.filter(key=token.key).count(), 0)
        self.assertIn(token.key, stdout)

    def test_delete_tokens_no_tokens(self):
        """delete_tokens does not exist: raise CommandError."""
        with self.assertRaisesRegex(
            CommandError, "^There are no tokens to be deleted$"
        ) as exc:
            call_command(
                'delete_tokens',
                '--token',
                '9deefd915ecd1009bf7598c1d4acf9a3bbfb8bd9e0c08b4bdc9',
            )

        self.assertEqual(exc.exception.returncode, 3)

    def test_delete_tokens_no_tokens_force(self):
        """delete_tokens returns exit code 0 and prints error message."""
        stdout, stderr, _ = call_command(
            'delete_tokens',
            '--force',
            '--token',
            '9deefd915ecd1009bf7598c1d4acf9a3bbfb8bd9e0c08b4bdc93d099b9a38aa2',
        )

        self.assertEqual('There are no tokens to be deleted\n', stdout)

    def test_delete_tokens_confirmation(self):
        """delete_tokens doesn't delete the token (user does not confirm)."""
        token = Token.objects.create()

        cmd = DeleteTokensCommand()
        cmd.input_file = io.StringIO('N\n')

        call_command(cmd, '--token', token.key)

        self.assertQuerysetEqual(Token.objects.filter(key=token.key), [token])

    def test_delete_tokens_confirmed(self):
        """delete_tokens delete the token (confirmed by the user)."""
        token = Token.objects.create()

        cmd = DeleteTokensCommand()
        cmd.input_file = io.StringIO('y\n')

        call_command(cmd, '--token', token.key)

        self.assertEqual(Token.objects.filter(key=token.key).count(), 0)
