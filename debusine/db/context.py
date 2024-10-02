# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""
Context for database and permission operations.

This is based on asgiref.local.Local, which Django also uses to preserve global
state in requests: see for example
`django.urls.base.set_urlconf`/`get_urlconf`, as used by
`django.urls.reverse()`.

This has a few possibly unexpected behaviours when using threads or asyncio
tasks:

* If a new thread is started, it will see the application context reset to
  empty values
* If a new asyncio task is started, it will see the application context reset
  to empty values.

Note that the same gotchas would apply when `django.urls.reverse` tries to
check if `request.urlconf` was previously set to a non-default value.

Threads or tasks that need application context values or reverse url resolution
need to explicitly implement ways to inherit the caller's
`asgiref.local.Local`-backed state that they need.
"""

from collections.abc import Generator
from contextlib import contextmanager

from asgiref.local import Local

from debusine.db.models import Scope, Workspace


class ContextConsistencyError(Exception):
    """Raised if an inconsistency is found when setting application context."""


class Context:
    """Storage for Debusine application context."""

    # Use slots to catch typos in functions setting context variables
    __slots__ = ["_storage"]

    def __init__(self):
        """Initialize the default values."""
        super().__init__()
        self._storage = Local()

    @property
    def scope(self) -> Scope | None:
        """Get the current scope."""
        # One cannot set defaults in asgiref's Local, so we implement it here
        return getattr(self._storage, "scope", None)

    @scope.setter
    def scope(self, new_scope: Scope | None) -> None:
        """
        Set the current scope.

        If a workspace is currently set for a different scope, it will be set to
        None.
        """
        if new_scope is None:
            self._storage.scope = None
            self._storage.workspace = None
            return

        self._storage.scope = new_scope

        if (
            current_workspace := self.workspace
        ) is not None and current_workspace.scope != new_scope:
            self._storage.workspace = None

    @property
    def workspace(self) -> Workspace | None:
        """Get the current workspace."""
        # One cannot set defaults in asgiref's Local, so we implement it here
        return getattr(self._storage, "workspace", None)

    @workspace.setter
    def workspace(self, new_workspace: Workspace | None) -> None:
        """
        Set the current workspace.

        If the scope is not set, the scope will also be set using the
        workspace's scope.

        If the workspace belongs to a scope that is not the current scope,
        ContextConsistencyError is raised.
        """
        if new_workspace is None:
            self._storage.workspace = None
            return

        if (current_scope := self.scope) is None:
            self._storage.scope = new_workspace.scope
            self._storage.workspace = new_workspace
        elif current_scope == new_workspace.scope:
            self._storage.workspace = new_workspace
        else:
            raise ContextConsistencyError(
                f"workspace scope {new_workspace.scope.name!r}"
                f" does not match current scope {current_scope.name!r}"
            )

    def reset(self) -> None:
        """Reset the application context to default values."""
        self._storage.scope = None
        self._storage.workspace = None

    @contextmanager
    def local(self) -> Generator[None, None, None]:
        """Restore application context when the context manager ends."""
        orig_scope = self.scope
        orig_workspace = self.workspace
        try:
            yield
        finally:
            self._storage.scope = orig_scope
            self._storage.workspace = orig_workspace


context = Context()
