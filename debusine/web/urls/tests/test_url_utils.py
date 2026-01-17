# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine URL helpers tests."""

from django.test import override_settings
from django.urls import reverse
from django.urls.exceptions import NoReverseMatch

from debusine.test.django import TestCase
from debusine.web.urls.url_utils import (
    make_absolute_archives,
    make_absolute_webui,
    urlconf_archives,
)


@override_settings(DEBUSINE_URL_SCHEME="test_scheme", DEBUSINE_FQDN="test_fqdn")
class MakeAbsoluteWebuiTests(TestCase):
    """Tests for :py:func:`make_absolute_webui`."""

    def test_make_absolute_webui(self) -> None:
        self.assertEqual(
            make_absolute_webui("/foo/bar"), "test_scheme://test_fqdn/foo/bar"
        )


@override_settings(
    DEBUSINE_DEBIAN_ARCHIVE_URL_SCHEME="test_scheme",
    DEBUSINE_DEBIAN_ARCHIVE_PRIMARY_FQDN="test_fqdn",
)
class MakeAbsoluteArchivesTests(TestCase):
    """Tests for :py:func:`make_absolute_archives`."""

    def test_normal(self) -> None:
        self.assertEqual(
            make_absolute_archives("/foo/bar"),
            "test_scheme://test_fqdn/foo/bar",
        )

    @override_settings(DEBUG=True)
    def test_debug(self) -> None:
        self.assertEqual(
            make_absolute_archives("/foo/bar"),
            "/-/__archives__/foo/bar",
        )


class UrlconfArchivesTests(TestCase):
    """Tests for :py:func:`urlconf_archives`."""

    def test_reverse_default(self) -> None:
        """Test URL reverse in the default scope."""
        self.assertEqual(reverse("homepage:homepage"), "/")
        self.assertEqual(reverse("theme-selection"), "/-/theme/")
        with self.assertRaises(NoReverseMatch):
            self.assertEqual(
                reverse(
                    "archive-root",
                    kwargs={"scope": "testscope", "workspace": "testworkspace"},
                ),
                "/todo",
            )

    def test_reverse_in_archives(self) -> None:
        """Test URL reverse after setting a scope."""
        with urlconf_archives():
            with self.assertRaises(NoReverseMatch):
                self.assertEqual(reverse("homepage:homepage"), "/")
            self.assertEqual(reverse("theme-selection"), "/-/theme/")
            self.assertEqual(
                reverse(
                    "archive-root",
                    kwargs={"scope": "testscope", "workspace": "testworkspace"},
                ),
                "/testscope/testworkspace/",
            )

    @override_settings(DEBUG=True)
    def test_reverse_in_debug_archives(self) -> None:
        """Test URL reverse after setting a scope."""
        with urlconf_archives():
            with self.assertRaises(NoReverseMatch):
                self.assertEqual(reverse("homepage:homepage"), "/")
            self.assertEqual(reverse("theme-selection"), "/-/theme/")
            self.assertEqual(
                reverse(
                    "archive-root",
                    kwargs={"scope": "testscope", "workspace": "testworkspace"},
                ),
                "/testscope/testworkspace/",
            )
