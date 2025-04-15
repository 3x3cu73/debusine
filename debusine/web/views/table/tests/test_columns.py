# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for table columns."""

from debusine.db.models import User
from debusine.web.views.table import (
    Column,
    DateTimeColumn,
    NumberColumn,
    StringColumn,
    Table,
)
from debusine.web.views.table.columns import SortOption
from debusine.web.views.table.ordering import Ordering, Sort, order_by_tuple
from debusine.web.views.table.tests.test_table import TableTestCase


class ColumnTests(TableTestCase):
    """Tests for :py:class:`Column`."""

    def get_table_class(self) -> type[Table[User]]:
        class _Table(Table[User]):
            user = Column("User", ordering="username")
            email = StringColumn("Email", ordering="email")
            last_seen = DateTimeColumn("Last Seen", ordering="last_seen")
            age = NumberColumn("Age", ordering="age")
            extra = Column("Extra")

            default_column = "user"

        return _Table

    def test_column(self) -> None:
        """Test Column defaulting to StringColumn."""
        table = self._table(order="user")
        col = table.columns["user"]
        # We need to repr because Django's OrderBy does not support __eq__
        self.assertEqual(
            repr(col.sort_options),
            repr(
                {
                    "asc": SortOption(
                        "asc",
                        "sort-alpha-down",
                        "Alphabetical order",
                        order_by=order_by_tuple("username"),
                        query_string="order=user.asc",
                        active=True,
                    ),
                    "desc": SortOption(
                        "desc",
                        "sort-alpha-up-alt",
                        "Reverse alphabetical order",
                        order_by=order_by_tuple("-username"),
                        query_string="order=user.desc",
                        active=False,
                    ),
                }
            ),
        )
        self.assertEqual(str(col), "user")
        self.assertEqual(repr(col), "BoundColumn('user')")
        self.assertEqual(col.table, table)
        self.assertEqual(col.name, "user")
        self.assertEqual(col.sort, col.sort_options["asc"])
        self.assertEqual(
            col.get_context_data(),
            {"column": col, "shortcut": col.sort_options["desc"]},
        )

    def test_string_column(self) -> None:
        """Test StringColumn."""
        table = self._table(order="email")
        col = table.columns["email"]
        # We need to repr because Django's OrderBy does not support __eq__
        self.assertEqual(
            repr(col.sort_options),
            repr(
                {
                    "asc": SortOption(
                        "asc",
                        "sort-alpha-down",
                        "Alphabetical order",
                        order_by=order_by_tuple("email"),
                        query_string="order=email.asc",
                        active=True,
                    ),
                    "desc": SortOption(
                        "desc",
                        "sort-alpha-up-alt",
                        "Reverse alphabetical order",
                        order_by=order_by_tuple("-email"),
                        query_string="order=email.desc",
                        active=False,
                    ),
                }
            ),
        )
        self.assertEqual(str(col), "email")
        self.assertEqual(repr(col), "BoundColumn('email')")
        self.assertEqual(col.table, table)
        self.assertEqual(col.name, "email")
        self.assertEqual(col.sort, col.sort_options["asc"])
        self.assertEqual(
            col.get_context_data(),
            {"column": col, "shortcut": col.sort_options["desc"]},
        )

    def test_number_column(self) -> None:
        """Test NumberColumn."""
        table = self._table(order="age")
        col = table.columns["age"]
        # We need to repr because Django's OrderBy does not support __eq__
        self.assertEqual(
            repr(col.sort_options),
            repr(
                {
                    "asc": SortOption(
                        "asc",
                        "sort-numeric-down",
                        "Lowest first",
                        order_by=order_by_tuple("age"),
                        query_string="order=age.asc",
                        active=True,
                    ),
                    "desc": SortOption(
                        "desc",
                        "sort-numeric-up-alt",
                        "Highest first",
                        order_by=order_by_tuple("-age"),
                        query_string="order=age.desc",
                        active=False,
                    ),
                }
            ),
        )
        self.assertEqual(str(col), "age")
        self.assertEqual(repr(col), "BoundColumn('age')")
        self.assertEqual(col.table, table)
        self.assertEqual(col.name, "age")
        self.assertEqual(col.sort, col.sort_options["asc"])
        self.assertEqual(
            col.get_context_data(),
            {"column": col, "shortcut": col.sort_options["desc"]},
        )

    def test_datetime_column(self) -> None:
        """Test DateTimeColumn."""
        table = self._table(order="last_seen")
        col = table.columns["last_seen"]
        # We need to repr because Django's OrderBy does not support __eq__
        self.assertEqual(
            repr(col.sort_options),
            repr(
                {
                    "asc": SortOption(
                        "asc",
                        "sort-numeric-down",
                        "Oldest first",
                        order_by=order_by_tuple("last_seen"),
                        query_string="order=last_seen.asc",
                        active=True,
                    ),
                    "desc": SortOption(
                        "desc",
                        "sort-numeric-up-alt",
                        "Newest first",
                        order_by=order_by_tuple("-last_seen"),
                        query_string="order=last_seen.desc",
                        active=False,
                    ),
                }
            ),
        )
        self.assertEqual(str(col), "last_seen")
        self.assertEqual(repr(col), "BoundColumn('last_seen')")
        self.assertEqual(col.table, table)
        self.assertEqual(col.name, "last_seen")
        self.assertEqual(col.sort, col.sort_options["asc"])
        self.assertEqual(
            col.get_context_data(),
            {"column": col, "shortcut": col.sort_options["desc"]},
        )

    def test_shortcut_wraparound(self) -> None:
        """Test selecting the last ordering, shortcuts wraps to first."""
        table = self._table(order="email.desc")
        col = table.columns["email"]
        self.assertEqual(col.sort, col.sort_options["desc"])
        self.assertEqual(
            col.get_context_data(),
            {"column": col, "shortcut": col.sort_options["asc"]},
        )

    def test_render_current(self) -> None:
        """Render the current column."""
        table = self._table(order="user")
        col = table.columns["user"]
        assert col.sort is not None
        ctx = col.get_context_data()
        shortcut = ctx["shortcut"]
        tree = self.assertHTMLValid(self.render_widget(col))
        header = self.assertHasElement(tree, "body/div")[0]
        self.assertTextContentEqual(header.div[0], col.title)
        a = self.assertHasElement(header, "a")
        self.assertEqual(a.get("href"), "?" + shortcut.query_string)
        self.assertEqual(a.get("class"), "btn btn-sm active")
        self.assertEqual(a.i.get("class"), f"bi bi-{col.sort.icon}")
        self.assertEqual(
            a.i.get("title"), f"{col.sort.label} → {shortcut.label}"
        )
        ul = self.assertHasElement(header, "div/ul")
        self.assertEqual(
            ul.li[0].a.get("href"), "?" + col.sort_options["asc"].query_string
        )
        self.assertEqual(ul.li[0].a.get("class"), "dropdown-item active")
        self.assertEqual(
            ul.li[1].a.get("href"), "?" + col.sort_options["desc"].query_string
        )
        self.assertEqual(ul.li[1].a.get("class"), "dropdown-item")

    def test_render_inactive(self) -> None:
        """Render the current column."""
        table = self._table(order="email")
        col = table.columns["user"]
        ctx = col.get_context_data()
        shortcut = ctx["shortcut"]
        tree = self.assertHTMLValid(self.render_widget(col))
        header = self.assertHasElement(tree, "body/div")[0]
        self.assertTextContentEqual(header.div[0], col.title)
        a = self.assertHasElement(header, "a")
        self.assertEqual(a.get("href"), "?" + shortcut.query_string)
        self.assertEqual(a.get("class"), "btn btn-sm")
        self.assertEqual(a.i.get("class"), f"bi bi-{shortcut.icon}")
        self.assertEqual(a.i.get("title"), shortcut.label)
        ul = self.assertHasElement(header, "div/ul")
        self.assertEqual(
            ul.li[0].a.get("href"), "?" + col.sort_options["asc"].query_string
        )
        self.assertEqual(ul.li[0].a.get("class"), "dropdown-item")
        self.assertEqual(
            ul.li[1].a.get("href"), "?" + col.sort_options["desc"].query_string
        )
        self.assertEqual(ul.li[1].a.get("class"), "dropdown-item")

    def test_render_singlesort_active(self) -> None:
        """Render a column with only one sort order, active."""

        class _Table(Table[User]):
            user = DateTimeColumn(
                "User",
                ordering=Ordering(test=Sort("icon", "Label", "-last_seen")),
            )
            default_column = "user.test"

        table = self._table(table_class=_Table)
        col = table.columns["user"]
        assert col.sort is not None
        ctx = col.get_context_data()
        self.assertNotIn("shortcut", ctx)
        tree = self.assertHTMLValid(self.render_widget(col))
        header = self.assertHasElement(tree, "body/div")[0]
        self.assertTextContentEqual(header.div[0], col.title)
        span = self.assertHasElement(header, "span")
        self.assertEqual(span.get("class"), "btn btn-sm active")
        self.assertEqual(span.i.get("class"), f"bi bi-{col.sort.icon}")
        self.assertEqual(span.i.get("title"), col.sort.label)
        ul = self.assertHasElement(header, "div/ul")
        self.assertEqual(
            ul.li[0].a.get("href"), "?" + col.sort_options["test"].query_string
        )
        self.assertEqual(ul.li[0].a.get("class"), "dropdown-item active")
        self.assertEqual(len(ul.li), 1)

    def test_render_singlesort_inactive(self) -> None:
        """Render a column with only one sort order, inactive."""

        class _Table(Table[User]):
            user = DateTimeColumn(
                "User", ordering=Ordering(test=Sort("-last_seen", "Test"))
            )
            other = StringColumn("Name", ordering="first_name")
            default_column = "other"

        table = self._table(table_class=_Table)
        col = table.columns["user"]
        ctx = col.get_context_data()
        shortcut = ctx["shortcut"]
        tree = self.assertHTMLValid(self.render_widget(col))
        header = self.assertHasElement(tree, "body/div")[0]
        self.assertTextContentEqual(header.div[0], col.title)
        a = self.assertHasElement(header, "a")
        self.assertEqual(a.get("href"), "?" + shortcut.query_string)
        self.assertEqual(a.i.get("class"), f"bi bi-{shortcut.icon}")
        self.assertEqual(a.i.get("title"), shortcut.label)
        ul = self.assertHasElement(header, "div/ul")
        self.assertEqual(
            ul.li[0].a.get("href"), "?" + col.sort_options["test"].query_string
        )
        self.assertEqual(ul.li[0].a.get("class"), "dropdown-item")
        self.assertEqual(len(ul.li), 1)

    def test_render_unsortable(self) -> None:
        """Render the current column."""
        table = self._table(order="user")
        col = table.columns["extra"]
        ctx = col.get_context_data()
        self.assertNotIn("shortcut", ctx)
        tree = self.assertHTMLValid(self.render_widget(col))
        header = self.assertHasElement(tree, "body/div")[0]
        self.assertTextContentEqual(header.div[0], col.title)
        self.assertFalse(header.xpath("a"))
        self.assertFalse(header.xpath("div/ul"))

    def test_inactive(self) -> None:
        """Test a simple use case."""
        table = self._table()
        col = table.columns["email"]
        self.assertIs(col.table, table)
        self.assertIsNone(col.sort)
        self.assertHTMLValid(self.render_widget(col))

    def test_order_queryset_no_ordering(self) -> None:
        """Test ordering queryset with no ordering specified."""
        table = self._table()
        col = table.columns["extra"]
        self.assertIsNone(col.sort)
        self.assertEqual(col.sort_options, {})
        q = col.order_queryset(User.objects.all())
        self.assertFalse(q.ordered)
        tree = self.assertHTMLValid(self.render_widget(col))
        self.assertFalse(tree.xpath("//a"))

    def test_order_queryset_ascending(self) -> None:
        """Test ordering queryset ascending."""
        user1 = self.playground.create_user("user1")
        user2 = self.playground.create_user("user2")
        table = self._table(order="user")
        col = table.current_column
        q = col.order_queryset(User.objects.filter(username__startswith="user"))
        self.assertQuerySetEqual(q, [user1, user2])

    def test_order_queryset_descending(self) -> None:
        """Test ordering queryset descending."""
        user1 = self.playground.create_user("user1")
        user2 = self.playground.create_user("user2")
        table = self._table(order="user.desc")
        col = table.current_column
        q = col.order_queryset(User.objects.filter(username__startswith="user"))
        self.assertQuerySetEqual(q, [user2, user1])
