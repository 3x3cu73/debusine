# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Basic permission check infrastructure."""

import functools
from collections.abc import Callable
from typing import (
    Generic,
    Protocol,
    TYPE_CHECKING,
    TypeVar,
    Union,
    cast,
    overload,
)

from django.db.models import Model, Q, TextChoices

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


# In order to type annotate a decorator to be used for class methods with
# optional arguments, we cannot use Callable as it does not support optional
# arguments. We can use Protocol, but then we need to respecify the whole
# protocol for functions, which includes the descriptor protocol used to create
# bound methods (!!)
#
# See https://github.com/python/typing/discussions/1040
# See https://www.enricozini.org/blog/2024/python/typing-decorators-for-class-members-with-optional-arguments/  # noqa: #501
A1 = TypeVar("A1", covariant=True)


class BoundPermissionFilter(Protocol, Generic[A1]):
    """Protocol typing for bound permission filters."""

    def __call__(_, user: Union["User", "AnonymousUser", None] = None) -> A1:
        """Bound permission filter signature."""


class PermissionFilter(Protocol, Generic[A]):
    """Protocol typing for decorated permission filter functions."""

    # noqa annotations are overrides for flake8 being confused:
    # debusine/db/models/permissions.py:84:1: D418
    #   Function/ Method decorated with @overload shouldn't contain a docstring
    # debusine/db/models/permissions.py:81:1: D105
    #   Missing docstring in magic method

    # As well as vulture:
    # debusine/db/models/permissions.py:82:
    #   unused variable 'objtype' (100% confidence)

    @overload
    def __get__(  # noqa: D105
        self, obj: A, objtype: type[A] | None = None  # noqa: F841
    ) -> BoundPermissionFilter[A]: ...

    @overload
    def __get__(  # noqa: D105
        self, obj: None, objtype: type[A] | None = None  # noqa: F841
    ) -> "PermissionFilter[A]": ...

    def __get__(
        self, obj: A | None, objtype: type[A] | None = None  # noqa: F841
    ) -> BoundPermissionFilter[A] | "PermissionFilter[A]":
        """Implement function descriptor protocol for class methods."""

    def __call__(
        _, self: A, user: Union["User", "AnonymousUser", None] = None
    ) -> A:
        """Unbound permission filter signature."""


def permission_filter(
    f: Callable[[A, Union["User", "AnonymousUser", None]], A]
) -> PermissionFilter[A]:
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

    return cast(PermissionFilter[A], wrapper)
