# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for model permissions."""
from typing import ClassVar

from django.contrib.auth.models import AnonymousUser
from django.db import models

from debusine.db.context import ContextConsistencyError, context
from debusine.db.models import Group, Scope, User, system_user
from debusine.db.models.permissions import (
    ROLES,
    permission_check,
    permission_filter,
)
from debusine.test.django import TestCase


@permission_filter
def perm_filter(
    queryset: models.QuerySet[User],
    user: User | AnonymousUser | None = None,
) -> models.QuerySet[User]:
    """Payload for testing the permission_filter decorator."""
    assert user is not None
    if user.is_authenticated:
        return queryset.filter(pk=user.pk)
    else:
        return queryset.none()


class PermissionsTests(TestCase):
    """Tests for permission infrastructure."""

    scope: ClassVar[Scope]
    scope1: ClassVar[Scope]
    user: ClassVar[User]
    user1: ClassVar[User]
    group: ClassVar[Group]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        cls.scope = cls.playground.default_scope
        cls.scope1 = cls.playground.get_or_create_scope("scope")
        cls.user = cls.playground.get_default_user()
        cls.user1 = cls.playground.create_user("user1")
        cls.group, _ = Group.objects.get_or_create(
            name="Owners", scope=cls.scope
        )
        cls.scope.assign_role(Scope.Roles.OWNER, cls.group)

    def test_ROLES(self) -> None:
        """Test the ROLES Q object."""
        self.assertQuerysetEqual(
            Scope.objects.filter(ROLES(self.user, Scope.Roles.OWNER)), []
        )
        self.group.users.add(self.user)
        self.assertQuerysetEqual(
            Scope.objects.filter(ROLES(self.user, Scope.Roles.OWNER)),
            [self.scope],
        )

    def test_permission_check(self) -> None:
        """Test the permission_check decorator."""

        class _Resource(models.Model):
            class Meta:
                managed = False

            @permission_check
            def _pred(
                self, user: User | AnonymousUser | None  # noqa: U100
            ) -> bool:
                return False

        res = _Resource()

        self.assertFalse(res._pred())
        with context.disable_permission_checks():
            self.assertTrue(res._pred())

    def test_permission_filter_explicit_user(self) -> None:
        """Test permission_filter with an explicit user."""
        for user, expected in (
            (self.user, [self.user]),
            (AnonymousUser(), []),
            (self.user1, [self.user1]),
        ):
            with self.subTest(user=user):
                self.assertQuerysetEqual(
                    perm_filter(User.objects.all(), user),
                    expected,
                    ordered=False,
                )

    def test_permission_filter_default_user(self) -> None:
        """Test permission_filter with the context user."""
        context.set_scope(self.scope)
        context.set_user(self.user)

        self.assertQuerysetEqual(
            perm_filter(User.objects.all(), self.user), [self.user]
        )

        # If user is not passed, take it from context
        self.assertQuerysetEqual(perm_filter(User.objects.all()), [self.user])

        # Disabling permission checks works for the current user
        with context.disable_permission_checks():
            self.assertQuerysetEqual(
                perm_filter(User.objects.all(), self.user),
                [system_user(), self.user, self.user1],
                ordered=False,
            )

        # Disabling permission checks does not work for another user
        with context.disable_permission_checks():
            self.assertQuerysetEqual(
                perm_filter(User.objects.all(), self.user1), [self.user1]
            )

    def test_permission_filter_default_without_context(self) -> None:
        """Test permission_filter with the default user but no context."""
        # Default user without context raises ContextConsistencyError
        with self.assertRaisesRegex(
            ContextConsistencyError, r"user was not set in context"
        ):
            perm_filter(User.objects.all())

        # But it works if permission checks are disabled
        with context.disable_permission_checks():
            self.assertQuerysetEqual(
                perm_filter(User.objects.all()),
                [system_user(), self.user, self.user1],
                ordered=False,
            )
