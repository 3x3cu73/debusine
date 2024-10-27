# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for application context."""

import asyncio
from collections.abc import Callable
from threading import Thread
from typing import Any, ClassVar

from django.db import connection

from debusine.db.context import ContextConsistencyError, context
from debusine.db.models import Scope, User, Workspace
from debusine.test.django import TestCase, TransactionTestCase


class TestAppContext(TestCase):
    """Test application context variables."""

    user: ClassVar[User]
    scope: ClassVar[Scope]
    workspace: ClassVar[Workspace]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        cls.scope = cls.playground.default_scope
        cls.workspace = cls.playground.get_default_workspace()
        cls.workspace.public = True
        cls.workspace.save()
        cls.user = cls.playground.get_default_user()

    def setUp(self):
        """Ensure context is not left dirty by a bug in a previous test."""
        super().setUp()
        context.reset()
        self.assertIsNone(context.scope)
        self.assertIsNone(context.workspace)

    def assert_context_initial(self) -> None:
        """Check that the context has initial values."""
        self.assertIsNone(context.user)
        self.assertIsNone(context.scope)
        self.assertIsNone(context._scope_roles.get())
        self.assertIsNone(context.workspace)
        self.assertIsNone(context._workspace_roles.get())
        self.assertFalse(context.permission_checks_disabled)

    def assert_context_all_set(self) -> None:
        """Check that the context has been set to default test values."""
        self.assertEqual(context.user, self.user)
        self.assertEqual(context.scope, self.scope)
        self.assertIsNotNone(context._scope_roles.get())
        self.assertEqual(context.workspace, self.workspace)
        self.assertIsNotNone(context._workspace_roles.get())
        self.assertTrue(context.permission_checks_disabled)

    def run_in_task(
        self, func: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> Any:
        """Run a callable in an asyncio task."""

        async def _task_main():
            return func(*args, **kwargs)

        async def _async_main():
            return await asyncio.create_task(_task_main())

        return asyncio.run(_async_main())

    def test_defaults(self) -> None:
        """Context variables are None by default."""
        self.assert_context_initial()

    def test_local_previously_none(self) -> None:
        """Using local() restores previously unset vars."""
        with context.local():
            context.set_scope(self.scope)
            context.set_user(self.user)
            context.set_workspace(self.workspace)
            context._permission_checks_disabled.set(True)
            self.assert_context_all_set()

        self.assert_context_initial()

    def test_local_previously_set(self) -> None:
        """Using local() restores previously set vars."""
        try:
            context.set_scope(self.scope)
            context.set_user(self.user)
            context.set_workspace(self.workspace)
            context._permission_checks_disabled.set(True)

            with context.local():
                context.reset()
                self.assert_context_initial()

            self.assert_context_all_set()
        finally:
            context.reset()

    def test_reset(self) -> None:
        """Calling reset() sets context to its initial values."""
        context.set_scope(self.scope)
        context.set_user(self.user)
        context.set_workspace(self.workspace)
        context._permission_checks_disabled.set(True)
        self.assert_context_all_set()

        context.reset()
        self.assert_context_initial()

    def test_visibility_task(self) -> None:
        """Check visibility with asyncio tasks."""
        context.set_scope(self.scope)
        context.set_user(self.user)
        context.set_workspace(self.workspace)
        context._permission_checks_disabled.set(True)

        def _test():
            # Application context is preserved when entering a Task
            self.assert_context_all_set()
            context.reset()
            self.assert_context_initial()

        self.run_in_task(_test)

        # Changes made in another Task are isolated
        self.assert_context_all_set()

    def test_set_scope(self) -> None:
        """Test setting scope."""
        self.assertIsNone(context.scope)
        context.set_scope(self.scope)
        self.assertEqual(context.scope, self.scope)
        self.assertIsNone(context._scope_roles.get())
        self.assertIsNone(context.user)
        self.assertIsNone(context.workspace)
        self.assertIsNone(context._workspace_roles.get())
        self.assertFalse(context.permission_checks_disabled)

    def test_cannot_change_scope(self) -> None:
        """Changing scope is not allowed."""
        context.set_scope(self.scope)

        with self.assertRaisesRegex(
            ContextConsistencyError, "Scope was already set to debusine"
        ):
            context.set_scope(Scope(name="scope1"))

        self.assertEqual(context.scope, self.scope)
        self.assertIsNone(context._scope_roles.get())
        self.assertIsNone(context.user)
        self.assertIsNone(context.workspace)
        self.assertIsNone(context._workspace_roles.get())

    def test_set_user_without_scope(self) -> None:
        """Test setting user without scope."""
        with self.assertRaisesRegex(
            ContextConsistencyError, "Cannot set user before scope"
        ):
            context.set_user(self.user)
        self.assertIsNone(context.scope)
        self.assertIsNone(context._scope_roles.get())
        self.assertIsNone(context.user)
        self.assertIsNone(context.workspace)
        self.assertIsNone(context._workspace_roles.get())

    def test_cannot_change_user(self) -> None:
        """Changing user is not allowed."""
        user1 = User.objects.create(username="test1", email="test1@example.org")

        context.set_scope(self.scope)
        context.set_user(self.user)

        with self.assertRaisesRegex(
            ContextConsistencyError, "User was already set to playground"
        ):
            context.set_user(user1)

        self.assertEqual(context.scope, self.scope)
        self.assertIsNotNone(context._scope_roles.get())
        self.assertEqual(context.user, self.user)
        self.assertIsNone(context.workspace)
        self.assertIsNone(context._workspace_roles.get())

    def test_set_workspace_without_scope(self) -> None:
        """Test setting workspace without scope."""
        with self.assertRaisesRegex(
            ContextConsistencyError, "Cannot set workspace before scope"
        ):
            context.set_workspace(self.workspace)
        self.assertIsNone(context.workspace)
        self.assertIsNone(context._workspace_roles.get())

    def test_set_workspace_without_user(self) -> None:
        """Test setting workspace without user."""
        context.set_scope(self.scope)
        with self.assertRaisesRegex(
            ContextConsistencyError, "Cannot set workspace before user"
        ):
            context.set_workspace(self.workspace)
        self.assertIsNone(context.workspace)
        self.assertIsNone(context._workspace_roles.get())

    def test_cannot_change_workspace(self) -> None:
        """Changing workspace is not allowed."""
        workspace1 = Workspace(scope=self.scope, name="test1", public=True)

        context.set_scope(self.scope)
        context.set_user(self.user)
        context.set_workspace(self.workspace)

        with self.assertRaisesRegex(
            ContextConsistencyError,
            "Workspace was already set to debusine/System",
        ):
            context.set_workspace(workspace1)

        self.assertEqual(context.scope, self.scope)
        self.assertEqual(context.user, self.user)
        self.assertEqual(context.workspace, self.workspace)

    def test_set_workspace_wrong_scope(self) -> None:
        """Test scope/workspace.scope consistency checks."""
        scope1 = Scope(name="scope1")
        workspace1 = Workspace(scope=scope1, name="test1", public=True)

        context.set_scope(self.scope)
        context.set_user(self.user)
        with self.assertRaisesRegex(
            ContextConsistencyError,
            "workspace scope 'scope1' does not match current scope 'debusine'",
        ):
            context.set_workspace(workspace1)

        self.assertEqual(context.scope, self.scope)
        self.assertEqual(context.user, self.user)
        self.assertIsNone(context.workspace)
        self.assertIsNone(context._workspace_roles.get())

    def test_set_forbidden_workspace(self) -> None:
        """Test scope/workspace.scope consistency checks."""
        workspace1 = self.playground.create_workspace(
            scope=self.scope, name="workspace1"
        )

        context.set_scope(self.scope)
        context.set_user(self.user)
        with self.assertRaisesRegex(
            ContextConsistencyError,
            "User playground cannot access workspace debusine/workspace1",
        ):
            context.set_workspace(workspace1)

        self.assertEqual(context.scope, self.scope)
        self.assertEqual(context.user, self.user)
        self.assertIsNone(context.workspace)
        self.assertIsNone(context._workspace_roles.get())


class TestThread(TransactionTestCase):
    """Test thread isolation for application context."""

    def run_in_thread(
        self, func: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> Any:
        """Run a callable in a thread."""
        result: Any = None

        def _thread_main() -> None:
            nonlocal result
            try:
                result = func(*args, **kwargs)
            finally:
                connection.close()

        thread = Thread(target=_thread_main)
        thread.start()
        thread.join()

        return result

    def test_visibility_thread(self) -> None:
        """Check visibility with subthreads."""
        self.assertIsNone(context.scope)
        self.assertIsNone(context.user)
        self.assertIsNone(context._scope_roles.get())
        self.assertIsNone(context.workspace)
        self.assertIsNone(context._workspace_roles.get())
        self.assertFalse(context.permission_checks_disabled)

        with context.disable_permission_checks():
            scope = self.playground.get_or_create_scope(name="scope")
            workspace = self.playground.create_workspace(
                scope=scope, name="test", public=True
            )
            user = self.playground.get_default_user()

            scope1 = self.playground.get_or_create_scope(name="scope1")
            workspace1 = self.playground.create_workspace(
                scope=scope1, name="test1", public=True
            )
            user1 = self.playground.create_user("test1")

        context.set_scope(scope)
        context.set_user(user)
        context.set_workspace(workspace)

        def _test():
            # Application context is cleared when changing Thread
            self.assertIsNone(context.scope)
            self.assertIsNone(context._scope_roles.get())
            self.assertIsNone(context.user)
            self.assertIsNone(context.workspace)
            self.assertIsNone(context._workspace_roles.get())
            self.assertFalse(context.permission_checks_disabled)

            context.set_scope(scope1)
            context.set_user(user1)
            context.set_workspace(workspace1)
            context._permission_checks_disabled.set(True)

            self.assertEqual(context.scope, scope1)
            self.assertIsNotNone(context._scope_roles.get())
            self.assertEqual(context.user, user1)
            self.assertEqual(context.workspace, workspace1)
            self.assertIsNotNone(context._workspace_roles.get())
            self.assertTrue(context.permission_checks_disabled)

        self.run_in_thread(_test)

        self.assertEqual(context.scope, scope)
        self.assertIsNotNone(context._scope_roles.get())
        self.assertEqual(context.user, user)
        self.assertEqual(context.workspace, workspace)
        self.assertIsNotNone(context._workspace_roles.get())
        self.assertFalse(context.permission_checks_disabled)
