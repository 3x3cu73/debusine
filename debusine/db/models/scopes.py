# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Data models for db scopes."""

import re
from typing import Any, Generic, TYPE_CHECKING, TypeAlias, TypeVar, Union, cast

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import QuerySet, UniqueConstraint

from debusine.db.context import context
from debusine.db.models import permissions
from debusine.db.models.permissions import (
    Predicate,
    permission_check,
    permission_filter,
)

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser
    from django_stubs_ext.db.models import TypedModelMeta

    from debusine.db.models.auth import Group, User
else:
    TypedModelMeta = object

#: Name of the fallback scope used for transitioning to scoped models
FALLBACK_SCOPE_NAME = "debusine"

#: Scope names reserved for use in toplevel URL path components
RESERVED_SCOPE_NAMES = frozenset(
    (
        "accounts",
        "admin",
        "api",
        "api-auth",
        "artifact",
        "task-status",
        "user",
        "workers",
        "work-request",
        "workspace",
    )
)

#: Regexp matching the structure of scope names
scope_name_regex = re.compile(r"^[A-Za-z][A-Za-z0-9+._-]*$")


def is_valid_scope_name(value: str) -> bool:
    """Check if value is a valid scope name."""
    if value in RESERVED_SCOPE_NAMES:
        return False
    return bool(scope_name_regex.match(value))


def validate_scope_name(value: str) -> None:
    """Validate scope names."""
    if not is_valid_scope_name(value):
        raise ValidationError(
            "%(value)r is not a valid scope name", params={"value": value}
        )


class CanDisplay(Predicate["Scope", "ScopeQuerySet[Any]"]):
    @classmethod
    def do_check(
        cls,
        obj: "Scope",
        user: Union["User", "AnonymousUser"],
    ) -> bool:
        """Check permissions on a model."""
        return True

    @classmethod
    def do_filter(
        cls,
        queryset: "ScopeQuerySet[Any]",
        user: Union["User", "AnonymousUser"],
    ) -> "ScopeQuerySet[Any]":
        """Filter model objects."""
        return queryset


A = TypeVar("A")


class ScopeQuerySet(QuerySet["Scope", A], Generic[A]):
    """Custom QuerySet for Scope."""

    def current(self) -> "ScopeQuerySet[A]":
        """Keep only the current scope."""
        if context.scope is None:
            return self
        return self.filter(pk=context.scope.pk)

    can_display = CanDisplay.filter()
    # @permission_filter
    # def can_display(
    #     self, user: Union["User", "AnonymousUser", None] = None  # noqa: U100
    # ) -> "ScopeQuerySet[A]":
    #     """Keep only Scopes that can be displayed."""
    #     assert user is not None  # Enforced by decorator
    #     return self


class ScopeManager(models.Manager["Scope"]):
    """Manager for Scope model."""

    can_display = CanDisplay.manager_filter()

    def get_queryset(self) -> ScopeQuerySet[Any]:
        """Use the custom QuerySet."""
        return ScopeQuerySet(self.model, using=self._db)

    def get_roles_model(self) -> type["ScopeRole"]:
        """Get the model used for role assignment."""
        return ScopeRole


class ScopeRoles(permissions.Roles):
    """Available roles for a Scope."""

    OWNER = "owner", "Owner"


class Scope(models.Model):
    """
    Scope model.

    This is used to create different distinct sets of groups and workspaces
    """

    Manager: TypeAlias = ScopeManager
    QuerySet: TypeAlias = ScopeQuerySet
    Roles: TypeAlias = ScopeRoles

    objects = ScopeManager.from_queryset(ScopeQuerySet)()

    name = models.CharField(
        max_length=255, unique=True, validators=[validate_scope_name]
    )

    def __str__(self) -> str:
        """Return basic information of Scope."""
        return self.name

    can_display = CanDisplay.check()
    # @permission_check
    # def can_display(
    #    self, user: Union["User", "AnonymousUser", None] = None  # noqa: U100
    # ) -> bool:
    #    """Check if the scope can be displayed."""
    #    assert user is not None  # enforced by decorator
    #    if user == context.user and self == context.scope:
    #        return True
    #    return Scope.objects.can_display(user).filter(pk=self.pk).exists()

    def assign_role(
        self, role: "ScopeRole.Roles", group: "Group"
    ) -> "ScopeRole":
        """Assign a role to a group."""
        if group.scope != self:
            raise ValueError(f"group {group} is not in scope {self}")
        scope_role, _ = ScopeRole.objects.get_or_create(
            resource=self, group=group, role=role
        )
        return scope_role

    # See https://github.com/typeddjango/django-stubs/issues/1047 for the typing
    def get_roles(
        self, user: Union["User", "AnonymousUser"]
    ) -> ScopeQuerySet["ScopeRoles"]:
        """Get the roles of the user on this scope."""
        if not user.is_authenticated:
            result = ScopeRole.objects.none().values_list("role", flat=True)
        else:
            result = (
                ScopeRole.objects.filter(resource=self, group__users=user)
                .values_list("role", flat=True)
                .distinct()
            )
        # QuerySet sees a CharField, but we know it's a ScopeRoles enum
        return cast(ScopeQuerySet["ScopeRoles"], result)


class ScopeRole(models.Model):
    """Role assignments for scopes."""

    Roles: TypeAlias = ScopeRoles

    resource = models.ForeignKey(
        Scope,
        on_delete=models.PROTECT,
        related_name="roles",
    )

    group = models.ForeignKey(
        "Group",
        on_delete=models.PROTECT,
        related_name="scope_roles",
    )

    role = models.CharField(max_length=16, choices=Roles.choices)

    class Meta(TypedModelMeta):
        constraints = [
            UniqueConstraint(
                fields=["resource", "group", "role"],
                name="%(app_label)s_%(class)s_unique_resource_group_role",
            ),
        ]

    def __str__(self) -> str:
        """Return a description of the role assignment."""
        return f"{self.group}─{self.role}⟶{self.resource}"
