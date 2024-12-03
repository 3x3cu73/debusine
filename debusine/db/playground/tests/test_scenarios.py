# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the database playground scenarios."""

from debusine.db.context import context
from debusine.db.models import Scope, Workspace
from debusine.db.playground import scenarios
from debusine.test.django import TestCase


class DefaultScopeUserTest(TestCase):
    """Test DefaultScopeUser scenario."""

    def test_members(self) -> None:
        """Ensure we get the default members."""
        scenario = scenarios.DefaultScopeUser()
        self.playground.build_scenario(scenario)
        self.assertEqual(scenario.scope.name, "debusine")
        self.assertEqual(scenario.user.username, "playground")

    def test_set_context(self) -> None:
        """Test setting in context."""
        scenario = scenarios.DefaultScopeUser(set_current=True)
        self.playground.build_scenario(scenario, set_current=True)
        self.assertEqual(context.scope, scenario.scope)
        self.assertEqual(context.user, scenario.user)
        self.assertIsNone(context.workspace)

    def test_scope_owners(self) -> None:
        """Test scope_owners."""
        scenario = scenarios.DefaultScopeUser()
        scenario.build(self.playground)
        group = scenario.scope_owners
        self.assertQuerysetEqual(group.users.all(), [])
        self.assertEqual(
            group.scope_roles.get(resource=scenario.scope).role,
            Scope.Roles.OWNER,
        )


class DefaultContextTest(TestCase):
    """Test DefaultContext scenario."""

    def test_members(self) -> None:
        """Ensure we get the default members."""
        scenario = scenarios.DefaultContext()
        self.playground.build_scenario(scenario)
        self.assertEqual(scenario.scope.name, "debusine")
        self.assertEqual(scenario.user.username, "playground")
        self.assertEqual(scenario.workspace.name, "System")
        self.assertTrue(scenario.workspace.public)

    def test_set_context(self) -> None:
        """Test setting in context."""
        scenario = scenarios.DefaultContext(set_current=True)
        self.playground.build_scenario(scenario, set_current=True)
        self.assertEqual(context.scope, scenario.scope)
        self.assertEqual(context.user, scenario.user)
        self.assertEqual(context.workspace, scenario.workspace)

    def test_workspace_owners(self) -> None:
        """Test scope_owners."""
        scenario = scenarios.DefaultContext()
        scenario.build(self.playground)
        group = scenario.workspace_owners
        self.assertQuerysetEqual(group.users.all(), [])
        self.assertEqual(
            group.workspace_roles.get(resource=scenario.workspace).role,
            Workspace.Roles.OWNER,
        )
