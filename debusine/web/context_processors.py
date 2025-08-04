# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine template context processors."""
from typing import Any, TYPE_CHECKING

from django.conf import settings

if TYPE_CHECKING:  # pragma: no cover
    import enum

    import django.http


def server_info(
    request: "django.http.HttpRequest",  # noqa: U100
) -> dict[str, Any]:
    """Add general server information to the request context."""
    return {
        "DEBUSINE_FQDN": settings.DEBUSINE_FQDN,
    }


def application_context(
    request: "django.http.HttpRequest",  # noqa: U100
) -> dict[str, Any]:
    """Add general server information to the request context."""
    from debusine.db.context import context

    return {
        "scope": lambda: context.scope,
        "workspace": lambda: context.workspace,
    }


class EnumAdapter:
    """
    Present an enum as a dict, for easy lookup in templates.

    Since an enum type is a callable, Django tries to call it before
    looking up its values. This adapter works around that, by presenting the
    enumerated values as a dict
    """

    def __init__(self, enum: type["enum.Enum"]) -> None:
        """Wrap an enum class to access its values in templates."""
        self.enum = enum

    def __getitem__(self, key: str) -> Any:
        """Lookup an enum value using a dict-like interface."""
        return getattr(self.enum, key)


def enums(
    request: "django.http.HttpRequest",  # noqa: U100
) -> dict[str, Any]:
    """Add enum access to the request context."""
    from debusine.artifacts.models import CollectionCategory

    return {
        "CollectionCategory": EnumAdapter(CollectionCategory),
    }
