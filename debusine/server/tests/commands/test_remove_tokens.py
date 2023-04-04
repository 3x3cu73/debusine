# Copyright 2021-2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the management command remove_tokens."""


import io

from django.core.management import CommandError
from django.test import TestCase

from debusine.db.models import Token
from debusine.server.management.commands.remove_tokens import (
    Command as RemoveTokensCommand,
)
from debusine.server.tests.commands import call_command
from debusine.test import TestHelpersMixin


class RemoveTokensCommandTests(TestHelpersMixin, TestCase):
    """Tests for the remove_tokens command."""

    def test_remove_tokens(self):
        """remove_tokens deletes the token and prints the deleted key."""
        token = Token.objects.create()

        stdout, stderr, _ = call_command(
            'remove_tokens', '--yes', '--token', token.key
        )

        self.assertEqual(Token.objects.filter(key=token.key).count(), 0)
        self.assertIn(token.key, stdout)

    def test_remove_tokens_no_tokens(self):
        """remove_tokens returns exit code 1 and prints error message."""
        with self.assertRaisesRegex(
            CommandError, "^There are no tokens to be removed$"
        ), self.assertRaisesSystemExit(3):
            stdout, stderr, _ = call_command(
                'remove_tokens',
                '--token',
                '9deefd915ecd1009bf7598c1d4acf9a3bbfb8bd9e0c08b4bdc9',
            )

    def test_remove_tokens_no_tokens_force(self):
        """remove_tokens returns exit code 0 and prints error message."""
        stdout, stderr, _ = call_command(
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

        call_command(cmd, '--token', token.key)

        self.assertQuerysetEqual(Token.objects.filter(key=token.key), [token])

    def test_remove_tokens_confirmed(self):
        """remove_tokens delete the token (confirmed by the user)."""
        token = Token.objects.create()

        cmd = RemoveTokensCommand()
        cmd.input_file = io.StringIO('y\n')

        call_command(cmd, '--token', token.key)

        self.assertEqual(Token.objects.filter(key=token.key).count(), 0)
