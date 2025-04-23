# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the table ordering functions."""

from typing import cast

import lxml
from django.core.exceptions import ImproperlyConfigured
from django.db.models import F

from debusine.db.models import User
from debusine.test.django import TestCase
from debusine.web.views.table import (
    Column,
    DateTimeColumn,
    NumberColumn,
    StringColumn,
    Table,
)
from debusine.web.views.table.columns import BoundColumn
from debusine.web.views.table.ordering import (
    DateTimeOrdering,
    NumberOrdering,
    OrderBys,
    Ordering,
    Sort,
    StringOrdering,
    order_by_tuple,
)
from debusine.web.views.table.tests.test_table import TableTestCase


class OrderByTupleTests(TestCase):
    """Tests for :py:func:`order_by_tuple`."""

    def test_single(self) -> None:
        for val in (
            "name",
            F("name"),
            F("name").asc(),
            ["name"],
            [F("name")],
            [F("name").asc()],
        ):
            with self.subTest(val=val):
                self.assertEqual(
                    str(order_by_tuple(val)),
                    "(OrderBy(F(name), descending=False),)",
                )

    def test_multi(self) -> None:
        for val in (
            ["name1", "name2"],
            [F("name1"), F("name2")],
            [F("name1").asc(), F("name2").asc()],
            cast(OrderBys, ["name1", F("name2").asc()]),
            cast(OrderBys, [F("name1"), "name2"]),
        ):
            with self.subTest(val=val):
                self.assertEqual(
                    str(order_by_tuple(val)),
                    "(OrderBy(F(name1), descending=False),"
                    " OrderBy(F(name2), descending=False))",
                )


class OrderingTests(TestCase):
    """Tests for :py:class:`Ordering`."""

    def test_default_desc(self) -> None:
        """Test inferring descending with a single field."""
        for val in ("name", F("name"), F("name").asc()):
            with self.subTest(val=val):
                o = Ordering(val)
                self.assertEqual(list(o.options.keys()), ["asc", "desc"])
                self.assertEqual(
                    str(o.options["asc"].order_by),
                    "(OrderBy(F(name), descending=False),)",
                )
                self.assertEqual(
                    str(o.options["desc"].order_by),
                    "(OrderBy(F(name), descending=True),)",
                )

    def test_default_desc_multi(self) -> None:
        """Test inferring descending with a single field."""
        for val in (
            ("name1", "name2"),
            (F("name1"), F("name2")),
            (F("name1").asc(), F("name2").asc()),
        ):
            with self.subTest(val=val):
                o = Ordering(val)
                self.assertEqual(list(o.options.keys()), ["asc", "desc"])
                self.assertEqual(
                    str(o.options["asc"].order_by),
                    "(OrderBy(F(name1), descending=False),"
                    " OrderBy(F(name2), descending=False))",
                )
                self.assertEqual(
                    str(o.options["desc"].order_by),
                    "(OrderBy(F(name1), descending=True),"
                    " OrderBy(F(name2), descending=True))",
                )

    def test_asc_desc(self) -> None:
        """Test inferring descending with a single field."""
        o = Ordering("name1", "name2")
        self.assertEqual(list(o.options.keys()), ["asc", "desc"])
        self.assertEqual(
            str(o.options["asc"].order_by),
            "(OrderBy(F(name1), descending=False),)",
        )
        self.assertEqual(
            str(o.options["desc"].order_by),
            "(OrderBy(F(name2), descending=False),)",
        )

    def test_dash(self) -> None:
        """Test inferring descending with a single field."""
        o = Ordering("name", "-name")
        self.assertEqual(list(o.options.keys()), ["asc", "desc"])
        self.assertEqual(
            str(o.options["asc"].order_by),
            "(OrderBy(F(name), descending=False),)",
        )
        self.assertEqual(
            str(o.options["desc"].order_by),
            "(OrderBy(F(name), descending=True),)",
        )

    def test_kwargs(self) -> None:
        """Test passing fields as kwargs."""
        o = Ordering(asc="name", desc="-name")
        self.assertEqual(list(o.options.keys()), ["asc", "desc"])
        self.assertEqual(
            str(o.options["asc"].order_by),
            "(OrderBy(F(name), descending=False),)",
        )
        self.assertEqual(
            str(o.options["desc"].order_by),
            "(OrderBy(F(name), descending=True),)",
        )

    def test_arbitrary_incomplete(self) -> None:
        """Arbitrary orderings not fully specified: ImproperlyConfigured."""
        with self.assertRaisesRegex(
            ImproperlyConfigured,
            r"ordering that isn't 'asc' or 'desc'"
            r" needs to be given as full 'Sort' instances",
        ):
            Ordering(foo="foo")

    def test_arbitrary(self) -> None:
        """Test arbitrary orderings, with default icon."""
        o = Ordering(foo=Sort("foo", "Label", "icon"))
        self.assertEqual(list(o.options.keys()), ["foo"])
        self.assertEqual(o.options["foo"].label, "Label")
        self.assertEqual(o.options["foo"].icon, "icon")
        self.assertEqual(
            str(o.options["foo"].order_by),
            "(OrderBy(F(foo), descending=False),)",
        )

    def test_arbitrary_default_icon(self) -> None:
        """Test arbitrary orderings, with default icon."""
        o = Ordering(foo=Sort("foo", "Label"))
        self.assertEqual(list(o.options.keys()), ["foo"])
        self.assertEqual(o.options["foo"].label, "Label")
        self.assertEqual(o.options["foo"].icon, "sort-alpha-down")
        self.assertEqual(
            str(o.options["foo"].order_by),
            "(OrderBy(F(foo), descending=False),)",
        )

    def test_infer(self) -> None:
        """Infer label and icon (defaults to string)."""
        o = Ordering("name")
        self.assertEqual(o.options["asc"].label, "Alphabetical order")
        self.assertEqual(o.options["asc"].icon, "sort-alpha-down")
        self.assertEqual(o.options["desc"].label, "Reverse alphabetical order")
        self.assertEqual(o.options["desc"].icon, "sort-alpha-up-alt")


class StringOrderingTests(TestCase):
    """Tests for :py:class:`StringOrdering`."""

    def test_infer(self) -> None:
        """Infer label and icon."""
        o = StringOrdering("field")
        self.assertEqual(o.options["asc"].label, "Alphabetical order")
        self.assertEqual(o.options["asc"].icon, "sort-alpha-down")
        self.assertEqual(o.options["desc"].label, "Reverse alphabetical order")
        self.assertEqual(o.options["desc"].icon, "sort-alpha-up-alt")


class NumberOrderingTests(TestCase):
    """Tests for :py:class:`NumberOrdering`."""

    def test_infer(self) -> None:
        """Infer label and icon."""
        o = NumberOrdering("field")
        self.assertEqual(o.options["asc"].label, "Lowest first")
        self.assertEqual(o.options["asc"].icon, "sort-numeric-down")
        self.assertEqual(o.options["desc"].label, "Highest first")
        self.assertEqual(o.options["desc"].icon, "sort-numeric-up-alt")


class DateTimeOrderingTests(TestCase):
    """Tests for :py:class:`DateTimeOrdering`."""

    def test_infer(self) -> None:
        """Infer label and icon."""
        o = DateTimeOrdering("field")
        self.assertEqual(o.options["asc"].label, "Oldest first")
        self.assertEqual(o.options["asc"].icon, "sort-numeric-down")
        self.assertEqual(o.options["desc"].label, "Newest first")
        self.assertEqual(o.options["desc"].icon, "sort-numeric-up-alt")


class ShortcutIconTests(TableTestCase):
    """Tests for :py:class:`ShortcutIcon`."""

    def get_table_class(self) -> type[Table[User]]:
        class _Table(Table[User]):
            one = Column("One", ordering=Ordering(single=Sort("one", "One")))
            two = Column(
                "Two",
                ordering=Ordering(
                    first=Sort("first", "First"),
                    second=Sort("second", "Second"),
                ),
            )
            three = Column(
                "Three",
                ordering=Ordering(
                    first=Sort("first", "First"),
                    second=Sort("second", "Second"),
                    third=Sort("third", "Third"),
                ),
            )
            default_column = "one"

        return _Table

    def assertIcon(
        self,
        col: BoundColumn[User],
        current: str | None,
        next_: str | None,
        icon_for: str,
        title_for: str | tuple[str, str],
    ) -> lxml.objectify.ObjectifiedElement:
        """
        Check that the icon shows the current and next columns.

        :returns: the rendered body
        """
        assert col.ordering is not None
        current_order = (
            None if current is None else col.ordering.options[current]
        )
        next_order = None if next_ is None else col.ordering.options[next_]
        self.assertEqual(col.ordering.current, current_order)
        icon = col.ordering.get_sort_icon()
        ctx = icon.get_context_data()
        self.assertEqual(ctx["current"], current_order)
        self.assertEqual(ctx.get("next"), next_order)
        tree = self.assertHTMLValid(self.render_widget(icon))
        el_icon = self.assertHasElement(tree, "//body/*[self::a or self::span]")
        if next_order is not None:
            self.assertEqual(el_icon.tag, "a")
            self.assertEqual(el_icon.get("href"), "?" + next_order.query_string)
        if current_order is not None:
            self.assertEqual(el_icon.get("class"), "btn btn-sm active")
        else:
            self.assertEqual(el_icon.get("class"), "btn btn-sm")

        # Check icon glyph
        i = self.assertHasElement(el_icon, "i")
        self.assertEqual(
            i.get("class"), f"bi bi-{col.ordering.options[icon_for].icon}"
        )

        # Check icon title
        if isinstance(title_for, tuple):
            title = (
                col.ordering.options[title_for[0]].label
                + " → "
                + col.ordering.options[title_for[1]].label
            )
        else:
            title = col.ordering.options[title_for].label
        self.assertEqual(i.get("title"), title)

        return el_icon

    def test_one_inactive(self) -> None:
        """A single ordering option, not active."""
        col = self._column("one", qstring={"order": "two.first"})
        self.assertIcon(
            col, None, "single", icon_for="single", title_for="single"
        )

    def test_one_active(self) -> None:
        """A single ordering option, active."""
        col = self._column("one")
        self.assertIcon(
            col, "single", None, icon_for="single", title_for="single"
        )

    def test_two_inactive(self) -> None:
        """Two ordering options, not active."""
        col = self._column("two")
        self.assertIcon(col, None, "first", icon_for="first", title_for="first")

    def test_two_active_first(self) -> None:
        """Two ordering options, not active."""
        col = self._column("two", qstring={"order": "two.first"})
        self.assertIcon(
            col,
            "first",
            "second",
            icon_for="first",
            title_for=("first", "second"),
        )

    def test_two_active_second(self) -> None:
        """Two ordering options, not active."""
        col = self._column("two", qstring={"order": "two.second"})
        self.assertIcon(
            col,
            "second",
            "first",
            icon_for="second",
            title_for=("second", "first"),
        )

    def test_three_inactive(self) -> None:
        """Two ordering options, not active."""
        col = self._column("three")
        self.assertIcon(col, None, "first", icon_for="first", title_for="first")

    def test_three_active_first(self) -> None:
        """Two ordering options, not active."""
        col = self._column("three", qstring={"order": "three.first"})
        self.assertIcon(
            col,
            "first",
            "second",
            icon_for="first",
            title_for=("first", "second"),
        )

    def test_three_active_second(self) -> None:
        """Two ordering options, not active."""
        col = self._column("three", qstring={"order": "three.second"})
        self.assertIcon(
            col,
            "second",
            "third",
            icon_for="second",
            title_for=("second", "third"),
        )

    def test_three_active_third(self) -> None:
        """Two ordering options, not active."""
        col = self._column("three", qstring={"order": "three.third"})
        self.assertIcon(
            col,
            "third",
            "first",
            icon_for="third",
            title_for=("third", "first"),
        )


class BoundOrderingTests(TableTestCase):
    """Tests for :py:class:`BoundOrdering`."""

    def get_table_class(self) -> type[Table[User]]:
        class _Table(Table[User]):
            user = Column("User", ordering="username")
            email = StringColumn("Email", ordering="email")
            last_seen = DateTimeColumn("Last Seen", ordering="last_seen")
            age = NumberColumn("Age", ordering="age")
            extra = Column("Extra")

            default_column = "user"

        return _Table

    def test_order_queryset_inactive(self) -> None:
        """Test order_queryset when not current."""
        col = self._column("email", qstring={"order": "user"})
        queryset = User.objects.all()
        self.assertEqual(col.order_queryset(queryset), queryset)

    def test_column(self) -> None:
        """Test Column defaulting to StringColumn."""
        col = self._column("user", qstring={"order": "user"})
        assert col.ordering is not None
        self.assertEqual(list(col.ordering.options.keys()), ["asc", "desc"])

        s = col.ordering.options["asc"]
        self.assertEqual(s.label, "Alphabetical order")
        self.assertEqual(s.icon, "sort-alpha-down")
        self.assertEqual(s.ordering, col.ordering)
        self.assertEqual(s.name, "asc")
        self.assertEqual(s.query_string, "order=user.asc")
        self.assertTrue(s.active)
        self.assertEqual(col.ordering.current, s)

        s = col.ordering.options["desc"]
        self.assertEqual(s.label, "Reverse alphabetical order")
        self.assertEqual(s.icon, "sort-alpha-up-alt")
        self.assertEqual(s.ordering, col.ordering)
        self.assertEqual(s.name, "desc")
        self.assertEqual(s.query_string, "order=user.desc")
        self.assertFalse(s.active)

    def test_string_column(self) -> None:
        """Test StringColumn."""
        col = self._column("email", qstring={"order": "email"})
        assert col.ordering is not None
        self.assertEqual(list(col.ordering.options.keys()), ["asc", "desc"])

        s = col.ordering.options["asc"]
        self.assertEqual(s.label, "Alphabetical order")
        self.assertEqual(s.icon, "sort-alpha-down")
        self.assertEqual(s.ordering, col.ordering)
        self.assertEqual(s.name, "asc")
        self.assertEqual(s.query_string, "order=email.asc")
        self.assertTrue(s.active)
        self.assertEqual(col.ordering.current, s)

        s = col.ordering.options["desc"]
        self.assertEqual(s.label, "Reverse alphabetical order")
        self.assertEqual(s.icon, "sort-alpha-up-alt")
        self.assertEqual(s.ordering, col.ordering)
        self.assertEqual(s.name, "desc")
        self.assertEqual(s.query_string, "order=email.desc")
        self.assertFalse(s.active)

    def test_number_column(self) -> None:
        """Test NumberColumn."""
        col = self._column("age", qstring={"order": "age"})
        assert col.ordering is not None
        self.assertEqual(list(col.ordering.options.keys()), ["asc", "desc"])

        s = col.ordering.options["asc"]
        self.assertEqual(s.label, "Lowest first")
        self.assertEqual(s.icon, "sort-numeric-down")
        self.assertEqual(s.ordering, col.ordering)
        self.assertEqual(s.name, "asc")
        self.assertEqual(s.query_string, "order=age.asc")
        self.assertTrue(s.active)
        self.assertEqual(col.ordering.current, s)

        s = col.ordering.options["desc"]
        self.assertEqual(s.label, "Highest first")
        self.assertEqual(s.icon, "sort-numeric-up-alt")
        self.assertEqual(s.ordering, col.ordering)
        self.assertEqual(s.name, "desc")
        self.assertEqual(s.query_string, "order=age.desc")
        self.assertFalse(s.active)

    def test_datetime_column(self) -> None:
        """Test DateTimeColumn."""
        col = self._column("last_seen", qstring={"order": "last_seen"})
        assert col.ordering is not None
        self.assertEqual(list(col.ordering.options.keys()), ["asc", "desc"])

        s = col.ordering.options["asc"]
        self.assertEqual(s.label, "Oldest first")
        self.assertEqual(s.icon, "sort-numeric-down")
        self.assertEqual(s.ordering, col.ordering)
        self.assertEqual(s.name, "asc")
        self.assertEqual(s.query_string, "order=last_seen.asc")
        self.assertTrue(s.active)
        self.assertEqual(col.ordering.current, s)

        s = col.ordering.options["desc"]
        self.assertEqual(s.label, "Newest first")
        self.assertEqual(s.icon, "sort-numeric-up-alt")
        self.assertEqual(s.ordering, col.ordering)
        self.assertEqual(s.name, "desc")
        self.assertEqual(s.query_string, "order=last_seen.desc")
        self.assertFalse(s.active)
