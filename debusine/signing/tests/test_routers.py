# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for database routers."""

from django.db.utils import ConnectionRouter
from django.test import TestCase

from debusine.db.models import Artifact
from debusine.signing.models import Key


class SigningRouterTests(TestCase):
    """Unit tests for `SigningRouter`."""

    def test_db_for_read(self):
        """`db_for_read` sends read attempts to the correct database."""
        router = ConnectionRouter()
        self.assertEqual(router.db_for_read(Artifact), "default")
        self.assertEqual(router.db_for_read(Key), "signing_db")

    def test_db_for_write(self):
        """`db_for_write` sends write attempts to the correct database."""
        router = ConnectionRouter()
        self.assertEqual(router.db_for_write(Artifact), "default")
        self.assertEqual(router.db_for_write(Key), "signing_db")

    def test_allow_migrate(self):
        """`allow_migrate` only allows migrations in matching databases."""
        router = ConnectionRouter()
        self.assertIs(True, router.allow_migrate("default", "db"))
        self.assertIs(False, router.allow_migrate("signing_db", "db"))
        self.assertIs(False, router.allow_migrate("default", "signing"))
        self.assertIs(True, router.allow_migrate("signing_db", "signing"))
