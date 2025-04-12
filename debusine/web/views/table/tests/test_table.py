# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for tabular representation of querysets."""

from urllib.parse import urlencode

from django.db.models import QuerySet
from django.test import RequestFactory

from debusine.db.models import User
from debusine.test.django import TestCase
from debusine.web.views.table import OrderBys, Ordering, Table
from debusine.web.views.table.columns import ColumnState
from debusine.web.views.tests.utils import ViewTestMixin


class TableTestCase(ViewTestMixin, TestCase):
    """Common test infrastructure."""

    def get_table_class(self) -> type[Table[User]]:
        """Get the table class to use for tests."""
        return Table[User]

    def _table(
        self,
        queryset: QuerySet[User, User] | None = None,
        prefix: str = "",
        default_ordering: OrderBys | None = "username",
        table_class: type[Table[User]] | None = None,
        **kwargs: str,
    ) -> Table[User]:
        """Instantiate a table."""
        url = "/"
        if kwargs:
            url += "?" + urlencode(kwargs)
        request = RequestFactory().get(url)
        if queryset is None:
            queryset = User.objects.all()
        if table_class is None:
            table_class = self.get_table_class()
        return table_class(
            request=request,
            object_list=queryset,
            prefix=prefix,
            default_ordering=default_ordering,
        )


class TableTests(TableTestCase):
    """Tests for :py:class:`Table`."""

    @classmethod
    def setUpTestData(cls) -> None:
        """Initialize class data."""
        super().setUpTestData()
        for idx in range(10):
            cls.playground.create_user(f"user{idx:02d}")

    def get_table_class(self) -> type[Table[User]]:
        class _Table(Table[User]):
            def init(self) -> None:
                super().init()
                self.add_column("user", "User", Ordering("username"))

        return _Table

    def test_no_columns(self) -> None:
        """Test with no columns defined."""
        t = self._table()
        self.assertIsNone(t.current_column)
        self.assertQuerySetEqual(
            t.rows, list(User.objects.all().order_by("username"))
        )

    def test_column_not_current(self) -> None:
        """Test with no columns defined."""
        t = self._table()
        self.assertIsNone(t.current_column)
        self.assertQuerySetEqual(
            t.rows, list(User.objects.all().order_by("username"))
        )

    def test_column_current(self) -> None:
        """Test with no columns defined."""
        t = self._table(order="user")
        self.assertIs(t.current_column, t.columns["user"])
        assert t.current_column is not None
        self.assertEqual(t.current_column.state, ColumnState.ASCENDING)
        self.assertQuerySetEqual(
            t.rows, list(User.objects.all().order_by("username"))
        )

    def test_column_current_desc(self) -> None:
        """Test with no columns defined."""
        t = self._table(order="user", asc="0")
        self.assertIs(t.current_column, t.columns["user"])
        assert t.current_column is not None
        self.assertEqual(t.current_column.state, ColumnState.DESCENDING)
        self.assertQuerySetEqual(
            t.rows, list(User.objects.all().order_by("-username"))
        )

    def test_no_default_ordering(self) -> None:
        """Test with no default ordering."""
        t = self._table(
            queryset=User.objects.order_by("-username"), default_ordering=()
        )
        self.assertIsNone(t.current_column)
        self.assertQuerySetEqual(
            t.rows, list(User.objects.all().order_by("-username"))
        )
