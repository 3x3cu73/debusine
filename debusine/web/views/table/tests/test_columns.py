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
from debusine.web.views.table.columns import ColumnState, ColumnType, IconSet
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

    def test_default_column(self) -> None:
        """Test StringColumn."""
        table = self._table(order="user", foo="bar")
        col = table.columns["user"]
        self.assertEqual(col.column.ctype, ColumnType.STRING)
        self.assertEqual(
            col.iconset, IconSet("sort-alpha-down", "sort-alpha-up-alt")
        )

    def test_string_column(self) -> None:
        """Test StringColumn."""
        table = self._table(order="user", foo="bar")
        col = table.columns["email"]
        self.assertEqual(col.column.ctype, ColumnType.STRING)
        self.assertEqual(
            col.iconset, IconSet("sort-alpha-down", "sort-alpha-up-alt")
        )

    def test_number_column(self) -> None:
        """Test NumberColumn."""
        table = self._table(order="user", foo="bar")
        col = table.columns["age"]
        self.assertEqual(col.column.ctype, ColumnType.NUMBER)
        self.assertEqual(
            col.iconset, IconSet("sort-numeric-down", "sort-numeric-up-alt")
        )

    def test_datetime_column(self) -> None:
        """Test DateTimeColumn."""
        table = self._table(order="user", foo="bar")
        col = table.columns["last_seen"]
        self.assertEqual(col.column.ctype, ColumnType.DATETIME)
        self.assertEqual(
            col.iconset, IconSet("sort-numeric-down", "sort-numeric-up-alt")
        )

    def test_current(self) -> None:
        """Test the current sorting column."""
        table = self._table(order="user", foo="bar")
        col = table.columns["user"]
        self.assertEqual(col.state, ColumnState.ASCENDING)
        self.assertEqual(col.query_asc, "order=user&foo=bar&asc=1")
        self.assertEqual(col.query_desc, "order=user&foo=bar&asc=0")
        self.assertHTMLValid(self.render_widget(col))

    def test_inactive(self) -> None:
        """Test a simple use case."""
        table = self._table()
        col = table.columns["email"]
        self.assertIs(col.table, table)
        self.assertEqual(col.name, "email")
        self.assertEqual(col.title, "Email")
        self.assertEqual(col.state, ColumnState.INACTIVE)
        self.assertEqual(col.query_asc, "order=email&asc=1")
        self.assertEqual(col.query_desc, "order=email&asc=0")
        self.assertHTMLValid(self.render_widget(col))

    def test_order_queryset_no_ordering(self) -> None:
        """Test ordering queryset with no ordering specified."""
        table = self._table()
        extra = table.columns["extra"]
        q = extra.order_queryset(User.objects.all())
        self.assertFalse(q.ordered)

    def test_order_queryset_ascending(self) -> None:
        """Test ordering queryset ascending."""
        user1 = self.playground.create_user("user1")
        user2 = self.playground.create_user("user2")
        table = self._table(order="user", asc="1")
        col = table.current_column
        q = col.order_queryset(User.objects.filter(username__startswith="user"))
        self.assertQuerySetEqual(q, [user1, user2])

    def test_order_queryset_descending(self) -> None:
        """Test ordering queryset descending."""
        user1 = self.playground.create_user("user1")
        user2 = self.playground.create_user("user2")
        table = self._table(order="user", asc="0")
        col = table.current_column
        q = col.order_queryset(User.objects.filter(username__startswith="user"))
        self.assertQuerySetEqual(q, [user2, user1])
