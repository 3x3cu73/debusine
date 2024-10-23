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

This is currently based on ContextVar instead of asgiref.local.Local, because
the behaviour of Local is inconsistent across asgiref versions, and probably
buggy in asgiref 3.7+ (see https://github.com/django/asgiref/issues/473).

Ideally, this should eventually aligned with using the same
thread-local/task-local infrastructure that Django uses.

Note that when using threads, if a new thread is started, it will see the
application context reset to empty values: threads that need application
context values need to implement a way to inherit the caller's values.

Note that similar but more complicated gotchas would apply when
`django.urls.reverse` tries to check if `request.urlconf` was previously set to
a non-default value: threads and tasks that need reverse url resolution need to
be mindful of the inconsistencies in behaviour of the underlying
`asgiref.local.Local` implementation, and of asgiref issue #473.

See also https://code.djangoproject.com/ticket/35807
"""

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar

from django.contrib.auth.models import AnonymousUser

from debusine.db.models import Scope, User, Workspace


class ContextConsistencyError(Exception):
    """Raised if an inconsistency is found when setting application context."""


class Context:
    """
    Storage for Debusine application context.

    Setting the application context needs to be done in a specific order:

    1. ``context.set_scope()``
    2. ``context.set_user()``
    3. ``context.set_workspace()``

    This reflects the order in which information is available in the middleware
    chain, where scope is needed first in order to activate URL resolution,
    which is a prerequisite of the auth layer which will then populate the user.
    """

    # https://github.com/django/asgiref/issues/473

    # Use slots to catch typos in functions that set context variables
    __slots__ = ["_scope", "_user", "_workspace"]

    def __init__(self) -> None:
        """Initialize the default values."""
        super().__init__()
        self._scope: ContextVar[Scope | None] = ContextVar(
            "scope", default=None
        )
        self._user: ContextVar[User | AnonymousUser | None] = ContextVar(
            "user", default=None
        )
        self._workspace: ContextVar[Workspace | None] = ContextVar(
            "workspace", default=None
        )

    @property
    def scope(self) -> Scope | None:
        """Get the current scope."""
        return self._scope.get()

    def set_scope(self, new_scope: Scope) -> None:
        """
        Set the current scope.

        This needs to be called *before* ``set_user``.

        :raises ContextConsistencyError: if the scope had already been set
        """
        if (scope := self.scope) is not None:
            raise ContextConsistencyError(f"Scope was already set to {scope}")

        self._scope.set(new_scope)
        self._user.set(None)
        self._workspace.set(None)

    @property
    def user(self) -> User | AnonymousUser | None:
        """
        Get the current user.

        :return: the current user, or None if it has not been initialized yet
                 from the request
        """
        return self._user.get()

    def set_user(self, new_user: User | AnonymousUser) -> None:
        """
        Set the current user.

        This needs to be set *after* ``set_scope``.
        """
        if (scope := self.scope) is None:
            raise ContextConsistencyError("Cannot set user before scope")

        if (user := self.user) is not None:
            raise ContextConsistencyError(f"User was already set to {user}")

        if not Scope.can_display.test(scope, user=new_user):
            raise ContextConsistencyError(
                f"User {new_user} cannot access scope {scope}"
            )

        self._user.set(new_user)

    @property
    def workspace(self) -> Workspace | None:
        """Get the current workspace."""
        return self._workspace.get()

    def set_workspace(self, new_workspace: Workspace) -> None:
        """
        Set the current workspace.

        This needs to be called after ``set_scope`` and ``set_user``.
        """
        if (scope := self.scope) is None:
            raise ContextConsistencyError("Cannot set workspace before scope")

        if (user := self.user) is None:
            raise ContextConsistencyError("Cannot set workspace before user")

        if (workspace := self.workspace) is not None:
            raise ContextConsistencyError(
                f"Workspace was already set to {workspace}"
            )

        if new_workspace.scope != scope:
            raise ContextConsistencyError(
                f"workspace scope {new_workspace.scope.name!r}"
                f" does not match current scope {scope.name!r}"
            )

        if not Workspace.can_display.test(new_workspace, user=user):
            raise ContextConsistencyError(
                f"User {user} cannot access workspace {new_workspace}"
            )

        self._workspace.set(new_workspace)

    def reset(self) -> None:
        """Reset the application context to default values."""
        self._user.set(None)
        self._scope.set(None)
        self._workspace.set(None)

    @contextmanager
    def local(self) -> Generator[None, None, None]:
        """Restore application context when the context manager ends."""
        orig_user = self.user
        orig_scope = self.scope
        orig_workspace = self.workspace
        try:
            yield
        finally:
            self._user.set(orig_user)
            self._scope.set(orig_scope)
            self._workspace.set(orig_workspace)


context = Context()
