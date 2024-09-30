# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for application context."""

from contextvars import copy_context

from debusine.db import context
from debusine.db.models import Scope, Workspace
from debusine.test.django import TestCase


class TestAppContext(TestCase):
    """Test application context variables."""

    def test_defaults(self) -> None:
        """Context variables are None by default."""
        self.assertIsNone(context.scope.get())
        self.assertIsNone(context.workspace.get())

    def test_set_scope(self) -> None:
        """Test setting scope."""
        scope = Scope(name="scope")

        ctx = copy_context()
        ctx.run(context.set_scope, scope)
        self.assertEqual(ctx.get(context.scope), scope)
        # FIXME: mypy seems not to like Context.get with optional contextvars
        self.assertIsNone(ctx.get(context.workspace))  # type: ignore [arg-type]

        self.assertIsNone(context.scope.get())

    def test_set_workspace_after_scope(self) -> None:
        """Test setting scope and workspace separately."""
        scope = Scope(name="scope")
        workspace = Workspace(scope=scope, name="test")

        ctx = copy_context()
        ctx.run(context.set_scope, scope)
        ctx.run(context.set_workspace, workspace)
        self.assertEqual(ctx.get(context.scope), scope)
        self.assertEqual(ctx.get(context.workspace), workspace)

        self.assertIsNone(context.scope.get())
        self.assertIsNone(context.workspace.get())

    def test_set_scope_after_workspace(self) -> None:
        """Test setting workspace then scope."""
        scope1 = Scope(name="scope1")
        scope2 = Scope(name="scope2")
        workspace = Workspace(scope=scope1, name="test")

        ctx = copy_context()
        ctx.run(context.set_workspace, workspace)
        self.assertEqual(ctx.get(context.scope), scope1)
        self.assertEqual(ctx.get(context.workspace), workspace)

        ctx.run(context.set_scope, scope2)
        self.assertEqual(ctx.get(context.scope), scope2)
        # FIXME: mypy seems not to like Context.get with optional contextvars
        self.assertIsNone(ctx.get(context.workspace))  # type: ignore [arg-type]

        self.assertIsNone(context.scope.get())
        self.assertIsNone(context.workspace.get())

    def test_set_workspace_and_scope(self) -> None:
        """Test setting scope from workspace."""
        scope = Scope(name="scope")
        workspace = Workspace(scope=scope, name="test")

        ctx = copy_context()
        ctx.run(context.set_workspace, workspace)
        self.assertEqual(ctx.get(context.scope), scope)
        self.assertEqual(ctx.get(context.workspace), workspace)

        self.assertIsNone(context.scope.get())
        self.assertIsNone(context.workspace.get())

    def test_set_workspace_wrong_scope(self) -> None:
        """Test scope/workspace.scope consistency checks."""
        scope = Scope(name="scope")
        scope1 = Scope(name="scope1")
        workspace = Workspace(scope=scope1, name="test")

        ctx = copy_context()
        ctx.run(context.set_scope, scope)
        with self.assertRaisesRegex(
            context.ContextConsistencyError,
            "workspace scope 'scope1' does not match current scope 'scope'",
        ):
            ctx.run(context.set_workspace, workspace)
        self.assertEqual(ctx.get(context.scope), scope)
        self.assertIsNone(ctx.get(context.workspace))  # type: ignore [arg-type]

        self.assertIsNone(context.scope.get())
        self.assertIsNone(context.workspace.get())
