# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Permission check functions."""

import abc
from collections.abc import Collection, Generator
from contextlib import contextmanager
from typing import Any, Generic, TYPE_CHECKING, TypeAlias, TypeVar, Union, cast

from django.db import models
from django.db.models import (
    Manager,
    Model,
    Q,
    QuerySet,
    TextChoices,
    UniqueConstraint,
)

from debusine.db.context import context

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser
    from django_stubs_ext.db.models import TypedModelMeta

    from debusine.db.models import Group, User
else:
    TypedModelMeta = object


class RolesBase(TextChoices):
    """TextChoices used as roles."""


M = TypeVar("M", bound=Model)
MR = TypeVar("MR", bound=Model)
R = TypeVar("R", bound=RolesBase)


class ResourceManager(abc.ABC, Manager[M]):
    """Common methods for Managers of models with roles."""

    @abc.abstractmethod
    def get_roles_model(self) -> type["Model"]:
        """Get the model used for role assignment."""


# FIXME: I'm not sure this helps much besides providing a common assign_role, and maybe get_roles.
# FIXME: I'm not sure if get_roles is very significant in the future given !1231
class Resource(Model, Generic[MR, R]):
    """Common methods for Models with roles."""

    class Meta:
        abstract = True

    def assign_role(self, role: R, group: "Group") -> MR:
        """Assign a role to a group."""
        (
            assignment,
            _,
        ) = self.__class__.objects.get_roles_model().objects.get_or_create(
            resource=self, group=group, role=role
        )
        return assignment


# FIXME: this looks nice in principle, but mypy doesn't support dynamically
# generated base classes:
# debusine/db/models/scopes.py:…: error: Unsupported dynamic base class "resource_role_class"
def resource_role_class(model_class: type[M]):
    """Create a base class for role assignments."""

    roles_class: type[RolesBase] = cast(type[RolesBase], model_class.Roles)

    class ResourceRoleBase(Model):
        """Gives roles to groups on a resource model."""

        Roles: TypeAlias = roles_class

        resource = models.ForeignKey(
            model_class,
            on_delete=models.PROTECT,
            related_name="roles",
        )

        group = models.ForeignKey(
            "Group",
            on_delete=models.PROTECT,
            related_name="scope_roles",
        )

        role = models.CharField(max_length=16, choices=roles_class.choices)

        class Meta(TypedModelMeta):
            abstract = True
            constraints = [
                UniqueConstraint(
                    fields=["resource", "group", "role"],
                    name="%(app_label)s_%(class)s_unique_resource_group_role",
                ),
            ]

        def __str__(self) -> str:
            """Return a description of the role assignment."""
            return f"{self.group}─{self.role}⟶{self.resource}"

    return ResourceRoleBase


class ModelPredicate(abc.ABC, Manager[M]):
    """Permission predicate for a model."""

    @abc.abstractmethod
    def __call__(self, *, user: Union["User", "AnonymousUser"]) -> QuerySet[M]:
        """Return a QuerySet of objects matching the predicate."""

    def bulk_test(
        self,
        collection: Collection[M],
        *,
        user: Union["User", "AnonymousUser"],
    ) -> dict[M, bool]:
        """Annotate a collection of objects with the predicate value."""
        result = {obj: False for obj in collection}
        for o in self(user=user).filter(id__in=[obj.pk for obj in result]):
            result[o] = True
        return result

    def test(self, obj: M, *, user: Union["User", "AnonymousUser"]) -> bool:
        """Test the predicate on one object."""
        return self(user=user).filter(id=obj.pk).exists()

    @classmethod
    @contextmanager
    def mock_patch(
        cls, name: str, **kwargs: Any
    ) -> Generator["ModelPredicate[M]", None, None]:
        """
        Mock a model permission using this permission class.

        Example usage:

            with AllowAll.mock_patch("django.db.models.Workspace.can_display"):
                ...
        """
        from importlib import import_module
        from unittest import mock

        module_name, model_name, predicate_name = name.rsplit(".", 2)
        module = import_module(module_name)
        model_cls = getattr(module, model_name)
        with mock.patch(
            name, new=make_mock_predicate(model_cls, cls, **kwargs)
        ) as pred:
            yield pred


class AllowAll(ModelPredicate[M]):
    """Permission predicate that allows everything."""

    def __call__(
        self, *, user: Union["User", "AnonymousUser"]  # noqa: U100
    ) -> QuerySet[M]:
        """Return a QuerySet of objects matching the predicate."""
        return self.get_queryset()

    def bulk_test(
        self,
        collection: Collection[M],
        *,
        user: Union["User", "AnonymousUser"],  # noqa: U100
    ) -> dict[M, bool]:
        """Annotate a collection of objects with the predicate value."""
        return {obj: True for obj in collection}

    def test(
        self,
        obj: M,  # noqa: U100
        *,
        user: Union["User", "AnonymousUser"],  # noqa: U100
    ) -> bool:
        """Test the predicate on one object."""
        return True


class DenyAll(ModelPredicate[M]):
    """Permission predicate that denies everything."""

    def __call__(
        self, *, user: Union["User", "AnonymousUser"]  # noqa: U100
    ) -> QuerySet[M]:
        """Return a QuerySet of objects matching the predicate."""
        if context.permission_checks_disabled:
            return self.get_queryset()
        else:
            return self.get_queryset().none()

    def bulk_test(
        self,
        collection: Collection[M],
        *,
        user: Union["User", "AnonymousUser"],  # noqa: U100
    ) -> dict[M, bool]:
        """Annotate a collection of objects with the predicate value."""
        allowed = context.permission_checks_disabled
        return {obj: allowed for obj in collection}

    def test(
        self,
        obj: M,  # noqa: U100
        *,
        user: Union["User", "AnonymousUser"],  # noqa: U100
    ) -> bool:
        """Test the predicate on one object."""
        return context.permission_checks_disabled


class RequireRole(ModelPredicate[M], Generic[M, R]):
    """
    Permission predicate that requires the user to have a role.

    It optionally allows a fallback Q object, for example to include objects
    marked as public regardless of user roles.
    """

    def __init__(
        self,
        *,
        role: R,
        or_q: Q | None = None,
    ) -> None:
        """
        Store check requirements.

        :param role: the role the user must have
        :param or_q: if provided, a Q expression selecting objects for which
                     the role should not be checked
        """
        super().__init__()
        self._role = role
        self._or_q = or_q

    def __call__(
        self, *, user: Union["User", "AnonymousUser"]  # noqa: U100
    ) -> QuerySet[M]:
        """Return a QuerySet of objects matching the predicate."""
        if context.permission_checks_disabled:
            return self.get_queryset()

        constraints = Q()

        if user.is_authenticated:
            user_roles = (
                getattr(self.model, "objects")
                .get_roles_model()
                .objects.filter(group__users=user, role=self._role)
            )
            constraints |= Q(roles__in=user_roles)

        if self._or_q is not None:
            constraints |= self._or_q

        if constraints:
            return self.get_queryset().filter(constraints)
        else:
            return self.get_queryset().none()


class ListFilter(ModelPredicate[M]):
    """
    Model predicate that includes or excludes specific items.

    This is used mostly for mocks in testing.
    """

    def __init__(
        self, include: list[M] | None = None, exclude: list[M] | None = None
    ) -> None:
        """Store filter arguments."""
        super().__init__()
        self._include = include
        self._exclude = exclude

    def __call__(
        self, *, user: Union["User", "AnonymousUser"]  # noqa: U100
    ) -> QuerySet[M]:
        """Return a QuerySet of objects matching the predicate."""
        if context.permission_checks_disabled:
            return self.get_queryset()

        res = self.get_queryset()
        if self._include is not None:
            res = res.filter(pk__in=[x.pk for x in self._include])
        if self._exclude is not None:
            res = res.exclude(pk__in=[x.pk for x in self._exclude])
        return res


def make_mock_predicate(
    model_cls: type[M], predicate_cls: type[ModelPredicate[M]], /, **kwargs: Any
) -> ModelPredicate[M]:
    """Create a standalone mock version of the given predicate."""
    cls = type(
        "MockPredicate",
        (predicate_cls,),
        {
            "get_queryset": lambda self: getattr(model_cls, "objects").all(),
            "model": model_cls,
        },
    )
    result = cls(**kwargs)
    result.model = model_cls
    return result


# TODO:
# * Cache user roles for objects in application context, and make functions to
#   look up roles
# * Remove can_display_workspace
