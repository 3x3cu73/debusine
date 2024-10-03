# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for scope handling in views."""

import unittest
from collections.abc import Callable
from typing import Any, ClassVar, cast

import django.http
from django.conf import settings
from django.test import RequestFactory
from django.urls import reverse

from debusine.db.context import context
from debusine.db.models import Scope
from debusine.server.scopes import ScopeMiddleware, urlconf_scope
from debusine.test.django import TestCase


class URLScopeTests(unittest.TestCase):
    """Tests scope handling in views."""

    def setUp(self) -> None:
        """Reset context at the beginning of tests."""
        super().setUp()
        context.reset()

    def assertReverses(self, scope: str) -> None:
        """Check that URLs are reversed for the right scope."""
        # Non-scoped URL
        self.assertEqual(reverse("homepage:homepage"), "/")
        # Scoped URL
        self.assertEqual(reverse("workspaces:list"), f"/{scope}/workspace/")
        self.assertEqual(reverse('api:register'), "/api/1.0/worker/register/")

    def test_url_reverse_default(self) -> None:
        """Test URL reverse in the default scope."""
        self.assertIsNone(context.scope)
        self.assertReverses(settings.DEBUSINE_DEFAULT_SCOPE)

    def test_reverse_in_set_scope(self) -> None:
        """Test URL reverse after setting a scope."""
        with urlconf_scope("test"):
            self.assertReverses("test")

    def test_reverse_in_multiple_scopes(self) -> None:
        """Test URL reverse after setting a scope."""
        with urlconf_scope("test"):
            self.assertReverses("test")
        with urlconf_scope("other_test"):
            self.assertReverses("other_test")
        self.assertReverses(settings.DEBUSINE_DEFAULT_SCOPE)


class ScopeMiddlewareTests(TestCase):
    """Test ScopeMiddleware."""

    scope: ClassVar[Scope]

    @classmethod
    def setUpTestData(cls):
        """Set up a database layout for views."""
        super().setUpTestData()
        cls.scope = cls.playground.get_or_create_scope("scope")

    def get_middleware(self) -> ScopeMiddleware:
        """Instantiate a test ScopeMiddleware."""
        return ScopeMiddleware(
            cast(
                Callable[[django.http.HttpRequest], django.http.HttpResponse],
                lambda x: x,
            )
        )

    def request_for_path(
        self, path_info: str, **kwargs: Any
    ) -> django.http.HttpRequest:
        """Configure a request for path_info with the middleware."""
        request = RequestFactory().get(path_info, **kwargs)
        self.get_middleware()(request)
        return request

    def test_get_scope(self) -> None:
        """Test get_scope."""
        default = self.playground.default_scope
        mw = self.get_middleware()
        self.assertEqual(mw.get_scope(settings.DEBUSINE_DEFAULT_SCOPE), default)
        self.assertEqual(mw.get_scope("scope"), self.scope)
        self.assertIsNone(mw.get_scope("nonexistent"))

    def test_request_setup_debusine(self) -> None:
        """Test request setup with the fallback scope."""
        with context.local():
            request = self.request_for_path(
                f"/{settings.DEBUSINE_DEFAULT_SCOPE}/"
            )
            self.assertEqual(
                getattr(request, "urlconf"), "debusine.project.urls"
            )
            self.assertEqual(context.scope, self.playground.default_scope)

    def test_request_setup_api(self) -> None:
        """Test request setup for API calls."""
        with context.local():
            request = self.request_for_path("/api")
            self.assertEqual(
                getattr(request, "urlconf"), "debusine.project.urls"
            )
            self.assertEqual(context.scope, self.playground.default_scope)

    def test_request_setup_api_scope_in_header(self) -> None:
        """Test request setup for API calls with scope in header."""
        with context.local():
            # TODO: use headers={"X-Debusine-Scope": "scope"} from Django 4.2+
            request = self.request_for_path(
                "/api", HTTP_X_DEBUSINE_SCOPE="scope"
            )
            self.assertEqual(
                getattr(request, "urlconf"), "debusine.server._urlconfs.scope"
            )
            self.assertEqual(context.scope, self.scope)

    def test_request_setup_scope(self) -> None:
        """Test request setup with a valid scope."""
        with context.local():
            request = self.request_for_path("/scope/")
            self.assertEqual(
                getattr(request, "urlconf"), "debusine.server._urlconfs.scope"
            )
            self.assertEqual(context.scope, self.scope)

    def test_request_setup_wrong_scope(self) -> None:
        """Test request setup with an invalid scope."""
        with context.local():
            request = self.request_for_path("/wrongscope/")
            self.assertFalse(hasattr(request, "urlconf"))
            self.assertIsNone(context.scope)
