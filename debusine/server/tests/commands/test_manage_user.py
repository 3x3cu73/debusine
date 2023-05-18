# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the management command manage_token."""
from django.contrib.auth import get_user_model
from django.test import TestCase

from debusine.server.tests.commands import call_command


class ManageUserCommandTests(TestCase):
    """Tests for manage_token management command."""

    def setUp(self):
        """Create a default Token."""
        self.user = get_user_model().objects.create_user(
            username="bob", password="123456"
        )

    def test_change_email(self):
        """manage_user change-email changes the email."""
        email = "bob@bob.com"
        stdout, stderr, exit_code = call_command(
            "manage_user", "change-email", self.user.username, email
        )

        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")
        self.assertEqual(exit_code, 0)

        self.user.refresh_from_db()
        self.assertEqual(self.user.email, email)

    def test_change_email_username_not_found(self):
        """manage_user change-email user not found."""
        stdout, stderr, exit_code = call_command(
            "manage_user",
            "change-email",
            "non-existing-user",
            "email@example.com",
        )

        self.assertEqual(stdout, "")
        self.assertEqual(
            stderr, "Error: username non-existing-user not found\n"
        )
        self.assertEqual(exit_code, 1)
