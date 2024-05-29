# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Database routers."""

from typing import Any, TYPE_CHECKING

from django.db.models import Model

if TYPE_CHECKING:
    from django_stubs_ext.db.router import TypedDatabaseRouter
else:
    TypedDatabaseRouter = object


class SigningRouter(TypedDatabaseRouter):
    """Direct all signing models to their own database."""

    def db_for_read(self, model: type[Model], **hints: Any) -> str | None:
        """Send attempts to read signing models to signing_db."""
        if model._meta.app_label == "signing":
            return "signing_db"
        return None

    def db_for_write(self, model: type[Model], **hints: Any) -> str | None:
        """Send attempts to write signing models to signing_db."""
        if model._meta.app_label == "signing":
            return "signing_db"
        return None

    def allow_migrate(
        self,
        db: str,
        app_label: str,
        model_name: str | None = None,  # noqa: U100
        **hints: Any
    ) -> bool | None:
        """Make sure signing apps only appear in signing_db."""
        if app_label == "signing":
            return db == "signing_db"
        else:
            return db != "signing_db"
