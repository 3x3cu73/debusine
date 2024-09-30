# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Context for database and permission operations."""

from contextvars import ContextVar

from debusine.db.models import Scope, Workspace


class ContextConsistencyError(Exception):
    """Raised if an inconsistency is found when setting application context."""


#: Current Scope
scope: ContextVar[Scope | None] = ContextVar("scope", default=None)

#: Current Workspace
workspace: ContextVar[Workspace | None] = ContextVar("workspace", default=None)


def set_scope(new_scope: Scope) -> None:
    """
    Set the current scope.

    If a workspace is currently set for a different scope, it will be set to
    None.
    """
    scope.set(new_scope)

    if (
        current_workspace := workspace.get()
    ) is not None and current_workspace.scope != new_scope:
        workspace.set(None)


def set_workspace(new_workspace: Workspace) -> None:
    """
    Set the current workspace.

    If the scope is not set, the scope will also be set using the workspace's
    scope.

    If the workspace belongs to a scope that is not the current scope,
    ContextConsistencyError is raised.
    """
    current_scope = scope.get()
    if current_scope is None:
        scope.set(new_workspace.scope)
        workspace.set(new_workspace)
    elif current_scope == new_workspace.scope:
        workspace.set(new_workspace)
    else:
        raise ContextConsistencyError(
            f"workspace scope {new_workspace.scope.name!r}"
            f" does not match current scope {current_scope.name!r}"
        )
