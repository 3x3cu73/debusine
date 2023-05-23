# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the management command create_user."""
from django.contrib.auth import authenticate, get_user_model
from django.test import TestCase

from debusine.server.tests.commands import call_command


class CreateUserCommandTests(TestCase):
    """Tests for the create_token command."""

    def test_create_user(self):
        """create_user creates a new token and prints the password to stdout."""
        username = "bob"
        email = "bob@example.com"
        password, stderr, exit_code = call_command(
            "create_user", username, email
        )

        password = password.rstrip()
        self.assertEqual(len(password), 16)
        self.assertEqual(stderr, "")
        self.assertEqual(exit_code, 0)

        user = authenticate(request=None, username=username, password=password)

        self.assertIsInstance(user, get_user_model())

    def test_create_user_duplicated_username(self):
        """create_user return error message and exit_code=1."""
        username = "bob"
        email = "bob@example.com"
        call_command("create_user", username, email)
        stdout, stderr, exit_code = call_command("create_user", username, email)

        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            "Error: A user with this username or email already exists.\n",
        )
        self.assertEqual(exit_code, 1)

    def test_create_user_duplicated_email(self):
        """create_user return error message and exit_code=1."""
        email = "email@example.com"
        call_command("create_user", "bob", email)
        stdout, stderr, exit_code = call_command("create_user", "bob2", email)

        # self.assertEqual(stdout, "")
        self.assertEqual(
            stderr,
            "Error: A user with this username or email already exists.\n",
        )
        self.assertEqual(exit_code, 1)

    def test_create_user_with_email(self):
        """create_user set the user's email."""
        username = "bob"
        email = "bob@bob.com"
        call_command("create_user", username, email)

        user = get_user_model().objects.get(username=username)
        self.assertEqual(user.email, email)
