# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for debusine templatetags."""

from typing import ClassVar

from django.template import TemplateSyntaxError, engines
from django.test import RequestFactory

from debusine.db.context import context
from debusine.db.models import Scope, Workspace
from debusine.test.django import TestCase


class WithscopeTests(TestCase):
    """Tests for withscope tag."""

    scope1: ClassVar[Scope]
    scope2: ClassVar[Scope]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up a database layout for views."""
        super().setUpTestData()
        cls.scope1 = cls.playground.get_or_create_scope("scope1")
        cls.scope2 = cls.playground.get_or_create_scope("scope2")

    def setUp(self) -> None:
        """Reset context at the beginning of tests."""
        super().setUp()
        context.reset()

    def render(self, template_code: str) -> str:
        """Render a template from a string."""
        request = RequestFactory().get("/")
        template = engines["django"].from_string(template_code)
        return template.render({}, request=request)

    def test_context_accessors_defaults(self) -> None:
        """Test defaults for application context accessors."""
        self.assertEqual(self.render("{{scope.name}}"), "")
        self.assertEqual(self.render("{{workspace.name}}"), "")

    def test_context_accessors_populated(self) -> None:
        """Test application context accessors for populated contexts."""
        workspace1 = Workspace(scope=self.scope1, name="workspace1")
        workspace2 = Workspace(scope=self.scope2, name="workspace2")

        with context.local():
            context.workspace = workspace1
            self.assertEqual(self.render("{{scope.name}}"), "scope1")
            self.assertEqual(self.render("{{workspace.name}}"), "workspace1")

            context.scope = self.scope2
            context.workspace = workspace2

            self.assertEqual(self.render("{{scope.name}}"), "scope2")
            self.assertEqual(self.render("{{workspace.name}}"), "workspace2")

    def test_withscope(self) -> None:
        """Test withscope template tag."""
        with context.local():
            context.scope = self.scope1
            self.assertEqual(
                self.render(
                    "{% load debusine %}{{scope}}"
                    "{% withscope 'scope2' %}{{scope}}{% endwithscope %}"
                    "{{scope}}"
                ),
                "scope1scope2scope1",
            )

    def test_withscope_misspelled(self) -> None:
        """Test withscope with a misspelled variable."""
        with context.local():
            context.scope = self.scope1
            self.assertEqual(
                self.render(
                    "{% load debusine %}{{scope}}"
                    "{% withscope misspelled_var %}{{scope}}{% endwithscope %}"
                    "{{scope}}"
                ),
                "scope1scope1scope1",
            )

    def test_withscope_wrongtype(self) -> None:
        """Test withscope with a scope of an inappropriate type."""
        with context.local():
            context.scope = self.scope1
            self.assertEqual(
                self.render(
                    "{% load debusine %}{{scope}}"
                    "{% withscope 3 %}{{scope}}{% endwithscope %}"
                    "{{scope}}"
                ),
                "scope1scope1scope1",
            )

    def test_withscope_wrongscope(self) -> None:
        """Test withscope with a nonexistent scope."""
        with context.local():
            context.scope = self.scope1
            self.assertEqual(
                self.render(
                    "{% load debusine %}{{scope}}"
                    "{% withscope 'wrongscope' %}{{scope}}{% endwithscope %}"
                    "{{scope}}"
                ),
                "scope1scope1scope1",
            )

    def test_withscope_noarg(self) -> None:
        """Test withscope without args."""
        with self.assertRaisesRegex(
            TemplateSyntaxError, "withscope requires exactly one argument"
        ):
            self.render(
                "{% load debusine %}"
                "{% withscope %}{{scope}}{% endwithscope %}"
            ),

    def test_withscope_toomanyargs(self) -> None:
        """Test withscope with too many args."""
        with self.assertRaisesRegex(
            TemplateSyntaxError, "withscope requires exactly one argument"
        ):
            self.render(
                "{% load debusine %}"
                "{% withscope a b %}{{scope}}{% endwithscope %}"
            ),
