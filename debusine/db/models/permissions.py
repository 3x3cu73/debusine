# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Basic permission check infrastructure."""

import abc
import functools
from collections.abc import Callable
from typing import TYPE_CHECKING, TypeVar, Union

from django.db.models import Manager, Model, Q, QuerySet, TextChoices

from debusine.db.context import ContextConsistencyError, context

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser

    from debusine.db.models import User


class Roles(TextChoices):
    """TextChoices used as roles."""


M = TypeVar("M", bound=Model)
R = TypeVar("R", bound=Roles)
A = TypeVar("A")


def ROLES(user: "User", *roles: "Roles") -> Q:
    """Select elements for which user has at least one of the given roles."""
    return Q(roles__group__users=user, roles__role__in=roles)


def permission_check(f: Callable[[M], bool]) -> Callable[[M], bool]:
    """Implement common elements of permission checking predicates."""

    @functools.wraps(f)
    def wrapper(self: M) -> bool:
        if context.permission_checks_disabled:
            return True
        return f(self)

    return wrapper


def permission_filter(
    f: Callable[[A, Union["User", "AnonymousUser", None]], A]
) -> Callable[[A, Union["User", "AnonymousUser", None]], A]:
    """Implement common elements of permission filtering predicates."""

    @functools.wraps(f)
    def wrapper(
        self: A, user: Union["User", "AnonymousUser", None] = None
    ) -> A:
        if user is None:
            if (user := context.user) is None:
                # User has not been set in the context
                if context.permission_checks_disabled:
                    return self
                raise ContextConsistencyError("user was not set in context")
        if user == context.user and context.permission_checks_disabled:
            return self
        return f(self, user)

    return wrapper


class ResourceManager(abc.ABC, Manager[M]):
    """Common methods for Managers of models with roles."""

    @abc.abstractmethod
    def get_roles_model(self) -> type["Model"]:
        """Get the model used for role assignment."""
