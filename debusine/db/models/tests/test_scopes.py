# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the scopes models."""
from django.db import IntegrityError, transaction
from django.test import TestCase

from debusine.db.models import Scope


class ScopeTests(TestCase):
    """Tests for the Scope class."""

    def test_create(self) -> None:
        """Test basic behavior."""
        scope = Scope.objects.create(name="test")
        self.assertEqual(scope.name, "test")
        self.assertEqual(str(scope), "test")

    def test_unique(self) -> None:
        """Check that scopes are unique by name."""
        Scope.objects.create(name="test")
        with transaction.atomic():
            with self.assertRaisesRegex(
                IntegrityError,
                "duplicate key value violates unique constraint"
                ' "db_scope_name_key"',
            ):
                Scope.objects.create(name="test")
        Scope.objects.create(name="test1")

    def test_fallback(self) -> None:
        """The fallback scope for migrations exists."""
        scope = Scope.objects.get(name="debusine")
        self.assertEqual(scope.name, "debusine")
