# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for table columns."""

from unittest import mock

from debusine.db.models import User
from debusine.web.views.table import (
    Column,
    DateTimeColumn,
    NumberColumn,
    StringColumn,
    Table,
)
from debusine.web.views.table.ordering import Ordering, Sort
from debusine.web.views.table.tests.test_table import TableTestCase


class BoundColumnTests(TableTestCase):
    """Tests for :py:class:`BoundColumn`."""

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
        col = self._column("user")
        assert col.ordering is not None
        self.assertEqual(str(col), "user")
        self.assertEqual(repr(col), "BoundColumn('user')")
        self.assertEqual(col.name, "user")
        self.assertEqual(col.title, "User")
        self.assertEqual(list(col.ordering.options.keys()), ["asc", "desc"])
        self.assertEqual(
            col.ordering.options["asc"].label, "Alphabetical order"
        )
        ctx = col.get_context_data()
        self.assertEqual(ctx["column"], col)
        self.assertIn("sort_icon", ctx)

    def test_string_column(self) -> None:
        """Test StringColumn."""
        col = self._column("email")
        assert col.ordering is not None
        self.assertEqual(str(col), "email")
        self.assertEqual(repr(col), "BoundColumn('email')")
        self.assertEqual(col.name, "email")
        self.assertEqual(col.title, "Email")
        self.assertEqual(list(col.ordering.options.keys()), ["asc", "desc"])
        self.assertEqual(
            col.ordering.options["asc"].label, "Alphabetical order"
        )
        ctx = col.get_context_data()
        self.assertEqual(ctx["column"], col)
        self.assertIn("sort_icon", ctx)

    def test_number_column(self) -> None:
        """Test NumberColumn."""
        col = self._column("age")
        assert col.ordering is not None
        self.assertEqual(str(col), "age")
        self.assertEqual(repr(col), "BoundColumn('age')")
        self.assertEqual(col.name, "age")
        self.assertEqual(col.title, "Age")
        self.assertEqual(list(col.ordering.options.keys()), ["asc", "desc"])
        self.assertEqual(col.ordering.options["asc"].label, "Lowest first")
        ctx = col.get_context_data()
        self.assertEqual(ctx["column"], col)
        self.assertIn("sort_icon", ctx)

    def test_datetime_column(self) -> None:
        """Test DateTimeColumn."""
        col = self._column("last_seen")
        assert col.ordering is not None
        self.assertEqual(str(col), "last_seen")
        self.assertEqual(repr(col), "BoundColumn('last_seen')")
        self.assertEqual(col.name, "last_seen")
        self.assertEqual(col.title, "Last Seen")
        self.assertEqual(list(col.ordering.options.keys()), ["asc", "desc"])
        self.assertEqual(col.ordering.options["asc"].label, "Oldest first")
        ctx = col.get_context_data()
        self.assertEqual(ctx["column"], col)
        self.assertIn("sort_icon", ctx)

    def test_unsortable_column(self) -> None:
        """Test data of unsortable columns."""
        col = self._column("extra")
        self.assertEqual(str(col), "extra")
        self.assertEqual(repr(col), "BoundColumn('extra')")
        self.assertEqual(col.name, "extra")
        self.assertEqual(col.title, "Extra")
        self.assertIsNone(col.ordering)
        ctx = col.get_context_data()
        self.assertEqual(ctx["column"], col)
        self.assertNotIn("sort_icon", ctx)

    def test_order_queryset(self) -> None:
        """Test ordering a queryset with ordering options."""
        col = self._column("user")
        queryset = User.objects.all()
        with mock.patch.object(col.ordering, "order_queryset") as meth:
            col.order_queryset(queryset)
        meth.assert_called_once_with(queryset)

    def test_order_unsortable_queryset(self) -> None:
        """Test ordering a queryset without ordering options."""
        col = self._column("extra")
        queryset = User.objects.all()
        with mock.patch(
            "debusine.web.views.table.ordering.BoundOrdering.order_queryset"
        ) as meth:
            col.order_queryset(queryset)
        meth.assert_not_called()

        ordered = col.order_queryset(queryset)
        self.assertEqual(ordered, queryset)

    def test_render_current(self) -> None:
        """Render the current column."""
        col = self._column("user", qstring={"order": "user"})
        assert col.ordering is not None
        tree = self.assertHTMLValid(self.render_widget(col))
        header = self.assertHasElement(tree, "body/div")[0]
        self.assertTextContentEqual(header.div[0], col.title)
        ul = self.assertHasElement(header, "div/ul")
        self.assertEqual(
            ul.li[0].a.get("href"),
            "?" + col.ordering.options["asc"].query_string,
        )
        self.assertEqual(ul.li[0].a.get("class"), "dropdown-item active")
        self.assertEqual(
            ul.li[1].a.get("href"),
            "?" + col.ordering.options["desc"].query_string,
        )
        self.assertEqual(ul.li[1].a.get("class"), "dropdown-item")

    def test_render_inactive(self) -> None:
        """Render the current column."""
        table = self._table(qstring={"order": "email"})
        col = table.columns["user"]
        assert col.ordering is not None
        tree = self.assertHTMLValid(self.render_widget(col))
        header = self.assertHasElement(tree, "body/div")[0]
        self.assertTextContentEqual(header.div[0], col.title)
        ul = self.assertHasElement(header, "div/ul")
        self.assertEqual(
            ul.li[0].a.get("href"),
            "?" + col.ordering.options["asc"].query_string,
        )
        self.assertEqual(ul.li[0].a.get("class"), "dropdown-item")
        self.assertEqual(
            ul.li[1].a.get("href"),
            "?" + col.ordering.options["desc"].query_string,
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
        assert col.ordering is not None
        tree = self.assertHTMLValid(self.render_widget(col))
        header = self.assertHasElement(tree, "body/div")[0]
        self.assertTextContentEqual(header.div[0], col.title)
        ul = self.assertHasElement(header, "div/ul")
        self.assertEqual(
            ul.li[0].a.get("href"),
            "?" + col.ordering.options["test"].query_string,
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
        assert col.ordering is not None
        tree = self.assertHTMLValid(self.render_widget(col))
        header = self.assertHasElement(tree, "body/div")[0]
        self.assertTextContentEqual(header.div[0], col.title)
        ul = self.assertHasElement(header, "div/ul")
        self.assertEqual(
            ul.li[0].a.get("href"),
            "?" + col.ordering.options["test"].query_string,
        )
        self.assertEqual(ul.li[0].a.get("class"), "dropdown-item")
        self.assertEqual(len(ul.li), 1)

    def test_render_unsortable(self) -> None:
        """Render the current column."""
        table = self._table(qstring={"order": "user"})
        col = table.columns["extra"]
        self.assertIsNone(col.ordering)
        tree = self.assertHTMLValid(self.render_widget(col))
        header = self.assertHasElement(tree, "body/div")[0]
        self.assertTextContentEqual(header.div[0], col.title)
        self.assertFalse(header.xpath("a"))
        self.assertFalse(header.xpath("div/ul"))

    def test_inactive(self) -> None:
        """Test a simple use case."""
        table = self._table()
        col = table.columns["email"]
        assert col.ordering is not None
        self.assertIs(col.table, table)
        self.assertIsNone(col.ordering.current)
        self.assertHTMLValid(self.render_widget(col))

    def test_order_queryset_no_ordering(self) -> None:
        """Test ordering queryset with no ordering specified."""
        table = self._table()
        col = table.columns["extra"]
        self.assertIsNone(col.ordering)
        q = col.order_queryset(User.objects.all())
        self.assertFalse(q.ordered)
        tree = self.assertHTMLValid(self.render_widget(col))
        self.assertFalse(tree.xpath("//a"))

    def test_order_queryset_ascending(self) -> None:
        """Test ordering queryset ascending."""
        user1 = self.playground.create_user("user1")
        user2 = self.playground.create_user("user2")
        table = self._table(qstring={"order": "user"})
        col = table.current_column
        q = col.order_queryset(User.objects.filter(username__startswith="user"))
        self.assertQuerySetEqual(q, [user1, user2])

    def test_order_queryset_descending(self) -> None:
        """Test ordering queryset descending."""
        user1 = self.playground.create_user("user1")
        user2 = self.playground.create_user("user2")
        table = self._table(qstring={"order": "user.desc"})
        col = table.current_column
        q = col.order_queryset(User.objects.filter(username__startswith="user"))
        self.assertQuerySetEqual(q, [user2, user1])
