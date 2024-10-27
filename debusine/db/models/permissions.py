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
A1 = TypeVar("A1", covariant=True)


def ROLES(user: "User", *roles: "Roles") -> Q:
    """Select elements for which user has at least one of the given roles."""
    return Q(roles__group__users=user, roles__role__in=roles)


class BoundPermissionCheck(Protocol):
    """Protocol typing for bound permission checks."""

    def __call__(_, user: Union["User", "AnonymousUser", None] = None) -> bool:
        """Bound permission check signature."""


class PermissionCheck(Protocol, Generic[A]):
    """Protocol typing for decorated permission check functions."""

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
    ) -> BoundPermissionCheck: ...

    @overload
    def __get__(  # noqa: D105
        self, obj: None, objtype: type[A] | None = None  # noqa: F841
    ) -> "PermissionCheck[A]": ...

    def __get__(
        self, obj: A | None, objtype: type[A] | None = None  # noqa: F841
    ) -> Union[BoundPermissionCheck, "PermissionCheck[A]"]:
        """Implement function descriptor protocol for class methods."""

    def __call__(
        _, self, user: Union["User", "AnonymousUser", None] = None
    ) -> bool:
        """Unbound permission check signature."""


def permission_check(
    f: Callable[[M, Union["User", "AnonymousUser", None]], bool]
) -> PermissionCheck[M]:
    """Implement common elements of permission checking predicates."""

    @functools.wraps(f)
    def wrapper(
        self: M, user: Union["User", "AnonymousUser", None] = None
    ) -> bool:
        if user is None and (user := context.user) is None:
            # User has not been set in the context
            if context.permission_checks_disabled:
                return True
            raise ContextConsistencyError("user was not set in context")
        if user == context.user and context.permission_checks_disabled:
            return True
        return f(self, user)

    return cast(PermissionCheck[M], wrapper)


# In order to type annotate a decorator to be used for class methods with
# optional arguments, we cannot use Callable as it does not support optional
# arguments. We can use Protocol, but then we need to respecify the whole
# protocol for functions, which includes the descriptor protocol used to create
# bound methods (!!)
#
# See https://github.com/python/typing/discussions/1040
# See https://www.enricozini.org/blog/2024/python/typing-decorators-for-class-members-with-optional-arguments/  # noqa: #501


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
    ) -> Union[BoundPermissionFilter[A], "PermissionFilter[A]"]:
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
        if user is None and (user := context.user) is None:
            # User has not been set in the context
            if context.permission_checks_disabled:
                return self
            raise ContextConsistencyError("user was not set in context")
        if user == context.user and context.permission_checks_disabled:
            return self
        return f(self, user)

    return cast(PermissionFilter[A], wrapper)


# New implementation attempt


class CheckProtocol(Protocol):
    """Signature for permission checks."""

    def __call__(_, user: Union["User", "AnonymousUser", None] = None) -> bool:
        """Permission check signature."""


class FilterProtocol(Protocol, Generic[A1]):
    """Signature for permission filters."""

    def __call__(_, user: Union["User", "AnonymousUser", None] = None) -> A1:
        """Permission filter signature."""


class CheckMethod(Generic[M, A]):
    def __init__(self, pred: type["Predicate[M, A]"]) -> None:
        self.pred = pred
        self.name: str

    def __set_name__(self, owner: type[M], name: str) -> None:
        self.name = name

    def __get__(self, obj: M, objtype=None) -> CheckProtocol:
        f = functools.partial(self.pred.check_method, obj)
        setattr(obj, self.name, f)
        return f


class FilterMethod(Generic[M, A]):
    def __init__(self, pred: type["Predicate[M, A]"]) -> None:
        self.pred = pred
        self.name: str

    def __set_name__(self, owner: type[M], name: str) -> None:
        self.name = name

    def __get__(self, obj: A, objtype=None) -> FilterProtocol[A]:
        f = functools.partial(self.pred.filter_method, obj)
        setattr(obj, self.name, f)
        return f


class ManagerFilterMethod(Generic[M, A]):
    def __init__(self, pred: type["Predicate[M, A]"]) -> None:
        self.pred = pred
        self.name: str

    def __set_name__(self, owner: type[M], name: str) -> None:
        self.name = name

    def __get__(self, obj, objtype=None) -> FilterProtocol[A]:
        def f(user: Union["User", "AnonymousUser", None] = None) -> A:
            return self.pred.filter_method(obj.get_queryset(), user)

        setattr(obj, self.name, f)
        return f


# TODO: turning this into an ABC making mypy happy is an interesting task for
#       another time
class Predicate(Generic[M, A]):
    @classmethod
    def do_check(
        cls,
        obj: M,
        user: Union["User", "AnonymousUser"],
    ) -> bool:
        """Check permissions on a model."""
        raise NotImplementedError(f"{cls.__name__}.do_check")

    @classmethod
    def do_filter(
        cls,
        queryset: A,
        user: Union["User", "AnonymousUser"],
    ) -> A:
        """Filter model objects."""
        raise NotImplementedError(f"{cls.__name__}.do_filter")

    @classmethod
    def check_method(
        cls, obj: M, user: Union["User", "AnonymousUser", None] = None
    ) -> bool:
        if user is None and (user := context.user) is None:
            # User has not been set in the context
            if context.permission_checks_disabled:
                return True
            raise ContextConsistencyError("user was not set in context")
        if user == context.user and context.permission_checks_disabled:
            return True
        return cls.do_check(obj, user)

    @classmethod
    def filter_method(
        cls, queryset: A, user: Union["User", "AnonymousUser", None] = None
    ) -> A:
        if user is None and (user := context.user) is None:
            # User has not been set in the context
            if context.permission_checks_disabled:
                return queryset
            raise ContextConsistencyError("user was not set in context")
        if user == context.user and context.permission_checks_disabled:
            return queryset
        return cls.do_filter(queryset, user)

    @classmethod
    def check(cls) -> CheckMethod[M, A]:
        return CheckMethod(cls)

    @classmethod
    def filter(cls) -> FilterMethod[M, A]:
        return FilterMethod(cls)

    @classmethod
    def manager_filter(cls) -> ManagerFilterMethod[M, A]:
        return ManagerFilterMethod(cls)
