# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests the Place system."""

import lxml

from debusine.test.django import TestCase
from debusine.web.views.places import IndexPlace, ResourcePlace
from debusine.web.views.tests.utils import ViewTestMixin


class PlaceTestBase(ViewTestMixin, TestCase):
    """Common assertions for testing Place objects."""

    def assertNoIcon(self, element: lxml.objectify.ObjectifiedElement) -> None:
        """Ensure the element does not have an icon."""
        self.assertFalse(element.xpath("span"))

    def assertHasIcon(
        self,
        element: lxml.objectify.ObjectifiedElement,
        value: str,
        dump_on_error: bool = False,
    ) -> None:
        """Ensure the element contains the given icon."""
        span = self.assertHasElement(
            element, "span", dump_on_error=dump_on_error
        )
        self.assertEqual(span.get("class"), f"bi bi-{value}")
        self.assertTextContentEqual(span, "")

    def assertHasTooltip(
        self, element: lxml.objectify.ObjectifiedElement, value: str
    ) -> None:
        """Ensure the element contains the given icon."""
        self.assertEqual(element.get("title"), value)


class TestIndexPlace(PlaceTestBase):
    """Tests for the :py:class:`IndexPlace` class."""

    def test_as_nav(self) -> None:
        place = IndexPlace(title="test title", url="/test-url")
        tree = self.assertHTMLValid(place.as_nav())
        a = self.assertHasElement(tree, "//a")
        self.assertTextContentEqual(a, "test title")
        self.assertEqual(a.get("href"), "/test-url")

    def test_as_nav_icon(self) -> None:
        place = IndexPlace(
            title="test title",
            url="/test-url",
            icon="icon",
            description="description",
        )
        tree = self.assertHTMLValid(place.as_nav())
        a = self.assertHasElement(tree, "//a")
        self.assertTextContentEqual(a, "test title")
        self.assertEqual(a.get("href"), "/test-url")

        span = self.assertHasElement(a, "span")
        self.assertTextContentEqual(span, "")
        self.assertEqual(span.get("class"), "bi bi-icon")

    def test_as_head_title(self) -> None:
        place = IndexPlace(title="test title", url="url")
        tree = self.assertHTMLValid(place.as_head_title())
        title = self.assertHasElement(tree, "//title")
        self.assertTextContentEqual(title, "test title")

    def test_as_page_title(self) -> None:
        place = IndexPlace(title="test title", url="url")
        tree = self.assertHTMLValid(place.as_page_title())
        title = self.assertHasElement(tree, "//h1")
        self.assertTextContentEqual(title, "test title")

    def test_as_page_title_icon(self) -> None:
        place = IndexPlace(title="test title", url="url", icon="icon")
        tree = self.assertHTMLValid(place.as_page_title())
        h1 = self.assertHasElement(tree, "//h1")
        self.assertTextContentEqual(h1, "test title")
        self.assertNoIcon(h1)

    def test_as_page_title_icon_description(self) -> None:
        place = IndexPlace(
            title="test title",
            url="url",
            icon="icon",
            description="description",
        )
        tree = self.assertHTMLValid(place.as_page_title())
        h1 = self.assertHasElement(tree, "//h1")
        self.assertTextContentEqual(h1, "test title")
        self.assertNoIcon(h1)
        self.assertIsNone(h1.get("title"))

    def test_as_button(self) -> None:
        place = IndexPlace(title="test title", url="url")
        tree = self.assertHTMLValid(place.as_button())
        a = self.assertHasElement(tree, "//a")
        self.assertTextContentEqual(a, "test title")
        self.assertEqual(a.get("href"), "url")
        self.assertNoIcon(a)

    def test_as_button_icon(self) -> None:
        place = IndexPlace(title="test title", url="url", icon="icon")
        tree = self.assertHTMLValid(place.as_button())
        a = self.assertHasElement(tree, "//a")
        self.assertTextContentEqual(a, "test title")
        self.assertEqual(a.get("href"), "url")
        self.assertHasIcon(a, "icon")

    def test_as_button_description(self) -> None:
        place = IndexPlace(
            title="test title",
            url="url",
            description="description",
        )
        tree = self.assertHTMLValid(place.as_button())
        a = self.assertHasElement(tree, "//a")
        self.assertTextContentEqual(a, "test title")
        self.assertEqual(a.get("href"), "url")
        self.assertHasTooltip(a, "description")
        self.assertNoIcon(a)


class TestResourcePlace(PlaceTestBase):
    """Tests for the :py:class:`ResourcePlace` class."""

    def test_as_nav(self) -> None:
        place = ResourcePlace(
            title="test title", url="/test-url", breadcrumb="test"
        )
        tree = self.assertHTMLValid(place.as_nav())
        a = self.assertHasElement(tree, "//a")
        self.assertTextContentEqual(a, "test title")
        self.assertEqual(a.get("href"), "/test-url")

    def test_as_nav_icon(self) -> None:
        place = ResourcePlace(
            title="test title",
            url="/test-url",
            icon="icon",
            description="description",
            breadcrumb="test",
        )
        tree = self.assertHTMLValid(place.as_nav())
        a = self.assertHasElement(tree, "//a")
        self.assertTextContentEqual(a, "test title")
        self.assertEqual(a.get("href"), "/test-url")
        self.assertHasIcon(a, "icon")
        self.assertHasTooltip(a, "description")

    def test_as_head_title(self) -> None:
        place = ResourcePlace(title="test title", url="url", breadcrumb="test")
        tree = self.assertHTMLValid(place.as_head_title())
        title = self.assertHasElement(tree, "//title")
        self.assertTextContentEqual(title, "test title")

    def test_as_page_title(self) -> None:
        place = ResourcePlace(title="test title", url="url", breadcrumb="test")
        tree = self.assertHTMLValid(place.as_page_title())
        h1 = self.assertHasElement(tree, "//h1")
        self.assertTextContentEqual(h1, "test title")
        self.assertNoIcon(h1)

    def test_as_page_title_icon(self) -> None:
        place = ResourcePlace(
            title="test title", url="url", breadcrumb="test", icon="icon"
        )
        tree = self.assertHTMLValid(place.as_page_title())
        h1 = self.assertHasElement(tree, "//h1")
        self.assertTextContentEqual(h1, "test title")
        self.assertNoIcon(h1)

    def test_as_page_title_icon_title(self) -> None:
        place = ResourcePlace(
            title="test title", url="url", icon="icon", breadcrumb="breadcrumb"
        )
        tree = self.assertHTMLValid(place.as_page_title())
        h1 = self.assertHasElement(tree, "//h1")
        self.assertTextContentEqual(h1, "test title")
        self.assertNoIcon(h1)
