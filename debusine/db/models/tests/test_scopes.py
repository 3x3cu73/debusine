# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the scopes models."""
from typing import ClassVar

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from debusine.db.context import ContextConsistencyError, context
from debusine.db.models import Group, Scope
from debusine.db.models.scopes import ScopeRole, is_valid_scope_name
from debusine.test.django import TestCase


class ScopeManagerTests(TestCase):
    """Tests for the ScopeManager class."""

    def test_get_roles_model(self) -> None:
        """Test the get_roles_model method."""
        self.assertIs(Scope.objects.get_roles_model(), ScopeRole)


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
                # Only match constraint name to support non-english locales
                # "duplicate key value violates unique constraint"
                "db_scope_name_key",
            ):
                Scope.objects.create(name="test")
        Scope.objects.create(name="test1")

    def test_fallback(self) -> None:
        """The fallback scope for migrations exists."""
        scope = Scope.objects.get(name="debusine")
        self.assertEqual(scope.name, "debusine")

    def test_is_valid_scope_name(self) -> None:
        """Test is_valid_scope_name."""
        valid_names = (
            "debian",
            "debian-lts",
            "debusine",
            "c",
            "c++",
            "foo_bar",
            "foo.bar",
            "foo+bar",
            "tail_",
            "c--",
        )
        invalid_names = (
            "api",
            "admin",
            "user",
            "+tag",
            "-tag",
            ".profile",
            "_reserved",
        )

        for name in valid_names:
            with self.subTest(name=name):
                self.assertTrue(is_valid_scope_name(name))

        for name in invalid_names:
            with self.subTest(name=name):
                self.assertFalse(is_valid_scope_name(name))

    def test_scope_name_validation(self) -> None:
        """Test validation for scope names."""
        Scope(name="foo").full_clean()
        Scope(name="foo_").full_clean()
        with self.assertRaises(ValidationError) as exc:
            Scope(name="_foo").full_clean()
        self.assertEqual(
            exc.exception.message_dict,
            {'name': ["'_foo' is not a valid scope name"]},
        )

    def test_assign_role(self) -> None:
        """Test assigning roles."""
        scope = Scope.objects.create(name="Scope")
        group = Group.objects.create(name="Group", scope=scope)
        sr = scope.assign_role(ScopeRole.Roles.OWNER, group)
        self.assertEqual(sr.resource, scope)
        self.assertEqual(sr.group, group)
        self.assertEqual(sr.role, ScopeRole.Roles.OWNER)

        scope1 = Scope.objects.create(name="Scope1")
        group1 = Group.objects.create(name="Group", scope=scope1)
        with self.assertRaisesRegex(
            ValueError, r"group Scope1/Group is not in scope Scope"
        ):
            scope.assign_role(ScopeRole.Roles.OWNER, group1)

    def test_get_roles_not_authenticated(self) -> None:
        """Test Scope.get_roles when not authenticated."""
        scope = Scope.objects.create(name="Scope")
        user = AnonymousUser()
        self.assertQuerySetEqual(scope.get_roles(user), [])

    def test_get_roles(self) -> None:
        """Test Scope.get_roles."""
        scope = Scope.objects.create(name="Scope")
        group = Group.objects.create(name="Group", scope=scope)
        scope.assign_role(ScopeRole.Roles.OWNER, group)

        user = self.playground.get_default_user()
        self.assertQuerySetEqual(scope.get_roles(user), [])

        group.users.add(user)
        self.assertEqual(list(scope.get_roles(user)), [ScopeRole.Roles.OWNER])

    def test_get_roles_multiple_groups(self) -> None:
        """Test Scope.get_roles."""
        scope = Scope.objects.create(name="Scope")
        group1 = Group.objects.create(name="Group1", scope=scope)
        group2 = Group.objects.create(name="Group2", scope=scope)
        scope.assign_role(ScopeRole.Roles.OWNER, group1)
        scope.assign_role(ScopeRole.Roles.OWNER, group2)

        user = self.playground.get_default_user()
        self.assertQuerySetEqual(scope.get_roles(user), [])

        group1.users.add(user)
        self.assertEqual(list(scope.get_roles(user)), [ScopeRole.Roles.OWNER])

        group2.users.add(user)
        self.assertEqual(list(scope.get_roles(user)), [ScopeRole.Roles.OWNER])

    def test_current(self) -> None:
        """Test the current() QuerySet filter."""
        scope1 = self.playground.default_scope
        scope2 = Scope.objects.create(name="Scope2")
        for scope in (scope1, scope2):
            with self.subTest(scope=scope), context.local():
                context.reset()
                context.set_scope(scope)
                self.assertQuerySetEqual(Scope.objects.current(), [scope])

    def test_current_without_context_scope(self) -> None:
        """Test the current() QuerySet filter without scope set."""
        scope1 = self.playground.default_scope
        scope2 = Scope.objects.create(name="Scope2")
        self.assertQuerySetEqual(
            Scope.objects.current(), [scope1, scope2], ordered=False
        )

    def test_can_display(self) -> None:
        """Test the can_display predicate."""
        scope = self.playground.default_scope
        scope2 = Scope.objects.create(name="Scope2")
        for user in (AnonymousUser(), self.playground.get_default_user()):
            with self.subTest(user=user):
                with context.local():
                    context.reset()
                    context.set_scope(scope)
                    context.set_user(user)
                    self.assertTrue(scope.can_display())
                    self.assertQuerySetEqual(
                        Scope.objects.can_display(),
                        [scope, scope2],
                        ordered=False,
                    )

                with context.local():
                    context.reset()
                    context.set_scope(scope2)
                    context.set_user(user)
                    with self.assertRaisesRegex(
                        ContextConsistencyError,
                        "debusine is not the current scope",
                    ):
                        scope.can_display()
                    self.assertQuerySetEqual(
                        Scope.objects.can_display(),
                        [scope, scope2],
                        ordered=False,
                    )
                self.assertQuerySetEqual(
                    Scope.objects.can_display(user=user),
                    [scope, scope2],
                    ordered=False,
                )


class ScopeRoleTests(TestCase):
    """Tests for the ScopeRole class."""

    scope1: ClassVar[Scope]
    scope2: ClassVar[Scope]
    group1: ClassVar[Group]
    group2: ClassVar[Group]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        cls.scope1 = cls.playground.get_or_create_scope(name="Scope1")
        cls.scope2 = cls.playground.get_or_create_scope(name="Scope2")
        cls.group1 = Group.objects.create(name="Group1", scope=cls.scope1)
        cls.group2 = Group.objects.create(name="Group2", scope=cls.scope2)

    def test_str(self) -> None:
        """Test stringification."""
        sr = ScopeRole(
            group=self.group1, resource=self.scope1, role=ScopeRole.Roles.OWNER
        )
        self.assertEqual(str(sr), "Scope1/Group1─owner⟶Scope1")

    def test_assign_multiple_groups(self) -> None:
        """Multiple group can share a role on a scope."""
        ScopeRole.objects.create(
            group=self.group1, resource=self.scope1, role=ScopeRole.Roles.OWNER
        )
        ScopeRole.objects.create(
            group=self.group2, resource=self.scope1, role=ScopeRole.Roles.OWNER
        )

    def test_assign_multiple_scopes(self) -> None:
        """A group can be given a role in different scopes."""
        ScopeRole.objects.create(
            group=self.group1, resource=self.scope1, role=ScopeRole.Roles.OWNER
        )
        ScopeRole.objects.create(
            group=self.group1, resource=self.scope2, role=ScopeRole.Roles.OWNER
        )
