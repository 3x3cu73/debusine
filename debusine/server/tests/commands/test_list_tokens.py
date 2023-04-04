# Copyright 2021-2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the management command list_tokens."""


from django.test import TestCase

from debusine.db.models import Token
from debusine.server.tests.commands import call_command


class ListTokensCommandTests(TestCase):
    """Tests for the list_tokens command."""

    def test_list_tokens_no_filtering(self):
        """list_tokens print the token key."""
        token = Token.objects.create(owner='John', comment='Test comment')

        stdout, stderr, _ = call_command('list_tokens')

        self.assertIn(token.key, stdout)
        self.assertIn(token.owner, stdout)
        self.assertIn(token.created_at.isoformat(), stdout)
        self.assertEqual(stdout.count(str(token.enabled)), 1)
        self.assertIn(token.comment, stdout)

    def test_list_tokens_filtered_by_owner(self):
        """list_tokens print the correct filtered owners."""
        token_john = Token.objects.create(owner='John')
        token_bev = Token.objects.create(owner='Bev')

        stdout, stderr, _ = call_command('list_tokens', '--owner', 'John')

        self.assertIn(token_john.key, stdout)
        self.assertNotIn(token_bev.key, stdout)
