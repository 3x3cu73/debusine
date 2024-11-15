# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Test Django REST Framework authentication infrastructure for Debusine."""

from typing import Any, ClassVar

from django.contrib.auth.models import AnonymousUser
from django.test import Client, RequestFactory
from django.urls import reverse
from rest_framework.request import Request

from debusine.db.models import Token, User
from debusine.server.views.auth import DebusineTokenAuthentication
from debusine.test.django import TestCase


class DebusineTokenAuthenticationTests(TestCase):
    """Test DebusineTokenAuthentication."""

    token: ClassVar[Token]

    def authenticate(
        self, token: Token | str | None = None
    ) -> tuple[User | AnonymousUser | None, Token | None] | None:
        """Run the authentication method."""
        django_request = RequestFactory().get("/")
        setattr(django_request, "_debusine_token", token)
        request = Request(django_request)
        return DebusineTokenAuthentication().authenticate(request)

    def test_bare_token(self):
        """Check authenticating a bare token."""
        token = self.playground.create_bare_token()
        self.assertEqual(self.authenticate(token), (AnonymousUser(), token))

    def test_worker_token(self):
        """Check authenticating a worker token."""
        token = self.playground.create_worker_token()
        self.assertEqual(self.authenticate(token), (AnonymousUser(), token))

    def test_user_token(self):
        """Check authenticating a user token."""
        token = self.playground.create_user_token()
        self.assertEqual(
            self.authenticate(token),
            (self.playground.get_default_user(), token),
        )

    def test_both_token(self):
        """Check authenticating a user and worker token."""
        token = self.playground.create_worker_token()
        token.user = self.playground.get_default_user()
        token.save()
        self.assertEqual(self.authenticate(token), (token.user, token))

    def test_no_token(self):
        """Request without a token skip authentication."""
        self.assertIsNone(self.authenticate())


class WhoamiTests(TestCase):
    """Test authentication using the whoami view."""

    token: ClassVar[Token]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        cls.token = cls.playground.create_token_enabled()

    def whoami(
        self, token: Token | str | None = None, client: Client | None = None
    ) -> dict[str, Any]:
        """Call the whoami API view."""
        if client is None:
            client = self.client

        headers = {}
        if token:
            if isinstance(token, str):
                headers["token"] = token
            else:
                headers["token"] = token.key

        response = client.get(reverse("api:whoami"), headers=headers)
        return getattr(response, "data")

    def test_bare_token(self):
        """Try a bare token."""
        # Non-worker, non-user token
        self.assertEqual(
            self.whoami(self.token),
            {'auth': True, 'user': "<anon>", 'worker_token': False},
        )

    def test_worker_token(self):
        """Try a worker token."""
        # Worker token
        worker = self.playground.create_worker()
        worker.token = self.token
        worker.save()
        self.assertEqual(
            self.whoami(self.token),
            {'auth': True, 'user': "<anon>", 'worker_token': True},
        )

    def test_user_token(self):
        """Try a user token."""
        # Worker token
        user = self.playground.get_default_user()
        self.token.user = user
        self.token.save()
        self.assertEqual(
            self.whoami(self.token),
            {'auth': True, 'user': user.username, 'worker_token': False},
        )

    def test_both_token(self):
        """Try a user and workern token."""
        # Worker and user token
        user = self.playground.get_default_user()
        self.token.user = user
        self.token.save()
        worker = self.playground.create_worker()
        worker.token = self.token
        worker.save()
        self.assertEqual(
            self.whoami(self.token),
            {'auth': True, 'user': user.username, 'worker_token': True},
        )

    def test_no_token(self):
        """Try without a token."""
        self.assertEqual(
            self.whoami(),
            {'auth': False, 'user': "<anon>", 'worker_token': False},
        )

    def test_session_auth(self):
        """Try django auth."""
        user = self.playground.get_default_user()
        client = Client()
        client.force_login(user)
        self.assertEqual(
            self.whoami(client=client),
            {'auth': False, 'user': user.username, 'worker_token': False},
        )

    def test_token_key_does_not_exist(self):
        """Try a Token key that does not exist."""
        self.assertEqual(
            self.whoami("does-not-exist"),
            {'auth': False, 'user': "<anon>", 'worker_token': False},
        )

    def test_token_disabled(self):
        """Try a disabled Token."""
        # Worker and user token
        user = self.playground.get_default_user()
        self.token.user = user
        self.token.save()
        worker = self.playground.create_worker()
        worker.token = self.token
        worker.save()
        # But disabled
        self.token.disable()
        self.assertEqual(
            self.whoami(self.token),
            {'auth': False, 'user': "<anon>", 'worker_token': False},
        )
