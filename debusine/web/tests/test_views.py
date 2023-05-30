# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the views."""

from django.test import TestCase
from django.urls import reverse

from rest_framework import status

from debusine.db.models import User


class HomepageViewTests(TestCase):
    """Tests for the Homepage class."""

    def test_slash(self):
        """
        Slash (/) URL and homepage are the same.

        Make sure that the / is handled by the 'homepage' view.
        """
        self.assertEqual(reverse("homepage"), "/")

    def test_homepage(self):
        """Homepage view loads."""
        response = self.client.get(reverse("homepage"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertContains(response, "Welcome to debusine-server")

        login_url = reverse("login")

        expected_text = (
            f'<a href="{login_url}">Log in</a> to '
            f'browse artifacts in a private workspace.'
        )

        self.assertContains(response, expected_text)

    def test_homepage_logged_in(self):
        """User is logged in: contains "You are authenticated as: username"."""
        username = "testuser"
        password = "testpassword"

        User.objects.create_user(username=username, password=password)

        self.client.login(username=username, password=password)
        response = self.client.get(reverse("homepage"))

        logged_out_url = reverse("logout")

        expected_text = (
            f'You are authenticated as: {username}. '
            f'<a href="{logged_out_url}">Log out</a>.'
        )
        self.assertContains(response, expected_text)


class LoginViewTests(TestCase):
    """Tests for the LoginView class."""

    def test_successful_login(self):
        """Successful login redirect to the homepage with authenticated user."""
        username = "testuser"
        password = "testpassword"

        User.objects.create_user(username=username, password=password)

        response = self.client.post(
            reverse("login"), data={"username": username, "password": password}
        )

        self.assertRedirects(
            response, reverse("homepage"), status_code=status.HTTP_302_FOUND
        )
        self.assertTrue(response.wsgi_request.user.is_authenticated)
