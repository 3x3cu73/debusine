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
from django.db.models import Q

from debusine.db.models import Group, Scope, User, Workspace
from debusine.db.models.permissions import (
    AllowAll,
    DenyAll,
    ListFilter,
    RequireRole,
    make_mock_predicate,
)
from debusine.test.django import TestCase, override_permission


class PermissionTests(TestCase):
    """Tests for permission classes."""

    scope: ClassVar[Scope]
    scope1: ClassVar[Scope]
    user: ClassVar[User]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        cls.scope = cls.playground.default_scope
        cls.scope1 = cls.playground.get_or_create_scope("scope")
        cls.user = cls.playground.get_default_user()

    def test_allow_all_anonymous(self) -> None:
        """Test AllowAll predicate on the anonymous user."""
        user = AnonymousUser()
        pred = make_mock_predicate(Scope, AllowAll)

        self.assertQuerySetEqual(
            pred(user=user), [self.scope, self.scope1], ordered=False
        )
        self.assertEqual(
            pred.bulk_test([self.scope, self.scope1], user=user),
            {self.scope: True, self.scope1: True},
        )
        self.assertTrue(pred.test(self.scope, user=user))
        self.assertTrue(pred.test(self.scope1, user=user))

    def test_allow_all_user(self) -> None:
        """Test AllowAll predicate on a real user."""
        user = self.user
        pred = make_mock_predicate(Scope, AllowAll)

        self.assertQuerySetEqual(
            pred(user=user), [self.scope, self.scope1], ordered=False
        )
        self.assertEqual(
            pred.bulk_test([self.scope, self.scope1], user=user),
            {self.scope: True, self.scope1: True},
        )
        self.assertTrue(pred.test(self.scope, user=user))
        self.assertTrue(pred.test(self.scope1, user=user))

    def test_deny_all(self) -> None:
        """Test AllowAll predicate on the anonymous user."""
        user = AnonymousUser()
        pred = make_mock_predicate(Scope, DenyAll)

        self.assertQuerySetEqual(pred(user=user), [])
        self.assertEqual(
            pred.bulk_test([self.scope, self.scope1], user=user),
            {self.scope: False, self.scope1: False},
        )
        self.assertFalse(pred.test(self.scope, user=user))
        self.assertFalse(pred.test(self.scope1, user=user))

    def test_list_noop(self) -> None:
        """Test ListFilter predicate with no arguments: allows all."""
        user = self.user
        pred = make_mock_predicate(Scope, ListFilter)

        self.assertQuerySetEqual(
            pred(user=user), [self.scope, self.scope1], ordered=False
        )
        self.assertEqual(
            pred.bulk_test([self.scope, self.scope1], user=user),
            {self.scope: True, self.scope1: True},
        )
        self.assertTrue(pred.test(self.scope, user=user))
        self.assertTrue(pred.test(self.scope1, user=user))

    def test_list_include(self) -> None:
        """Test ListFilter with include."""
        user = self.user
        pred = make_mock_predicate(Scope, ListFilter, include=[self.scope])

        self.assertQuerySetEqual(pred(user=user), [self.scope])
        self.assertEqual(
            pred.bulk_test([self.scope, self.scope1], user=user),
            {self.scope: True, self.scope1: False},
        )
        self.assertTrue(pred.test(self.scope, user=user))
        self.assertFalse(pred.test(self.scope1, user=user))

    def test_list_exclude(self) -> None:
        """Test ListFilter with exclude."""
        user = self.user
        pred = make_mock_predicate(Scope, ListFilter, exclude=[self.scope])

        self.assertQuerySetEqual(pred(user=user), [self.scope1])
        self.assertEqual(
            pred.bulk_test([self.scope, self.scope1], user=user),
            {self.scope: False, self.scope1: True},
        )
        self.assertFalse(pred.test(self.scope, user=user))
        self.assertTrue(pred.test(self.scope1, user=user))

    def test_override_permission_with(self) -> None:
        """Test ModelPredicate.mock_patch."""
        with override_permission(
            "debusine.db.models.Scope.can_display", AllowAll
        ):
            self.assertTrue(Scope.can_display.test(self.scope, user=self.user))
        with override_permission(
            "debusine.db.models.Scope.can_display", DenyAll
        ):
            self.assertFalse(Scope.can_display.test(self.scope, user=self.user))

    @override_permission("debusine.db.models.Scope.can_display", DenyAll)
    def test_override_permission_decorator(self) -> None:
        """Test ModelPredicate.mock_patch."""
        self.assertFalse(Scope.can_display.test(self.scope, user=self.user))


class RequireRolePermissionTests(TestCase):
    """Tests for permission classes."""

    scope: ClassVar[Scope]
    owners: ClassVar[Group]
    public: ClassVar[Workspace]
    owned: ClassVar[Workspace]
    private: ClassVar[Workspace]
    user: ClassVar[User]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        cls.scope = cls.playground.default_scope
        cls.public = cls.playground.create_workspace(
            name="public", scope=cls.scope, public=True
        )
        cls.owned = cls.playground.create_workspace(
            name="owned", scope=cls.scope
        )
        cls.private = cls.playground.create_workspace(
            name="private", scope=cls.scope
        )
        cls.user = cls.playground.get_default_user()
        cls.owners = Group.objects.create(scope=cls.scope, name="Owners")
        cls.owners.users.add(cls.user)
        cls.owned.assign_role(Workspace.Roles.OWNER, cls.owners)

    def test_anonymous(self) -> None:
        """Test RequireRole predicate on the anonymous user."""
        user = AnonymousUser()
        pred = make_mock_predicate(
            Workspace, RequireRole, role=Workspace.Roles.OWNER
        )

        self.assertQuerySetEqual(pred(user=user), [])
        self.assertEqual(
            pred.bulk_test([self.public, self.owned, self.private], user=user),
            {self.public: False, self.owned: False, self.private: False},
        )
        self.assertFalse(pred.test(self.public, user=user))
        self.assertFalse(pred.test(self.owned, user=user))
        self.assertFalse(pred.test(self.private, user=user))

    def test_anonymous_or_q(self) -> None:
        """Test RequireRole predicate on the anonymous user, with or_q."""
        user = AnonymousUser()
        pred = make_mock_predicate(
            Workspace,
            RequireRole,
            role=Workspace.Roles.OWNER,
            or_q=Q(public=True),
        )

        self.assertQuerySetEqual(pred(user=user), [self.public])
        self.assertEqual(
            pred.bulk_test([self.public, self.owned, self.private], user=user),
            {self.public: True, self.owned: False, self.private: False},
        )
        self.assertTrue(pred.test(self.public, user=user))
        self.assertFalse(pred.test(self.owned, user=user))
        self.assertFalse(pred.test(self.private, user=user))

    def test_owner(self) -> None:
        """Test RequireRole a user."""
        user = self.user
        pred = make_mock_predicate(
            Workspace, RequireRole, role=Workspace.Roles.OWNER
        )

        self.assertQuerySetEqual(pred(user=user), [self.owned], ordered=False)
        self.assertEqual(
            pred.bulk_test([self.public, self.owned, self.private], user=user),
            {self.public: False, self.owned: True, self.private: False},
        )
        self.assertFalse(pred.test(self.public, user=user))
        self.assertTrue(pred.test(self.owned, user=user))
        self.assertFalse(pred.test(self.private, user=user))

    def test_owner_or_q(self) -> None:
        """Test RequireRole with or_q."""
        user = self.user
        pred = make_mock_predicate(
            Workspace,
            RequireRole,
            role=Workspace.Roles.OWNER,
            or_q=Q(public=True),
        )
        self.assertQuerySetEqual(
            pred(user=user), [self.owned, self.public], ordered=False
        )
        self.assertEqual(
            pred.bulk_test([self.public, self.owned, self.private], user=user),
            {self.public: True, self.owned: True, self.private: False},
        )
        self.assertTrue(pred.test(self.public, user=user))
        self.assertTrue(pred.test(self.owned, user=user))
        self.assertFalse(pred.test(self.private, user=user))
