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
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import UniqueConstraint

if TYPE_CHECKING:
    from django_stubs_ext.db.models import TypedModelMeta

    from debusine.db.models.auth import Group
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


class Scope(models.Model):
    """
    Scope model.

    This is used to create different distinct sets of groups and workspaces
    """

    name = models.CharField(
        max_length=255, unique=True, validators=[validate_scope_name]
    )

    def __str__(self) -> str:
        """Return basic information of Scope."""
        return self.name

    def assign_role(
        self, role: "ScopeRole.Roles", group: "Group"
    ) -> "ScopeRole":
        """Assign a role to a group."""
        if group.scope != self:
            raise ValueError(f"group {group} is not in scope {self}")
        scope_role, _ = ScopeRole.objects.get_or_create(
            scope=self, group=group, role=role
        )
        return scope_role


class ScopeRole(models.Model):
    """Role assignments for scopes."""

    class Roles(models.TextChoices):
        """Available roles for a Scope."""

        OWNER = "owner", "Owner"

    scope = models.ForeignKey(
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
                fields=["scope", "group", "role"],
                name="%(app_label)s_%(class)s_unique_scope_group_role",
            ),
        ]

    def __str__(self) -> str:
        """Return a description of the role assignment."""
        return f"{self.group.name}─{self.role}⟶{self.scope.name}"
