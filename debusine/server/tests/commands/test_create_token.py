# Copyright 2021-2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the management command create_token."""

from django.test import TestCase

from debusine.db.models import Token
from debusine.server.tests.commands import call_command


class CreateTokenCommandTests(TestCase):
    """Tests for the create_token command."""

    def test_create_token(self):
        """create_token creates a new token and prints the key on stdout."""
        stdout, stderr, _ = call_command('create_token', 'james')

        token = Token.objects.first()

        self.assertEqual(stdout, f'{token.key}\n')
        self.assertTrue(token.enabled)
