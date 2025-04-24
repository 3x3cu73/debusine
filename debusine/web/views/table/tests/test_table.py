# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for tabular representation of querysets."""

import abc
from urllib.parse import urlencode

from django.core.exceptions import ImproperlyConfigured
from django.db.models import QuerySet
from django.test import RequestFactory

from debusine.db.models import User
from debusine.test.django import TestCase
from debusine.web.views.table import Column, FilterText, Ordering, Sort, Table
from debusine.web.views.table.columns import BoundColumn
from debusine.web.views.tests.utils import ViewTestMixin


class TableTestCase(ViewTestMixin, TestCase, abc.ABC):
    """Common test infrastructure."""

    @abc.abstractmethod
    def get_table_class(self) -> type[Table[User]]:
        """Get the table class to use for tests."""

    def _table(
        self,
        queryset: QuerySet[User, User] | None = None,
        prefix: str = "",
        default_column: str | None = None,
        table_class: type[Table[User]] | None = None,
        qstring: dict[str, str] | None = None,
    ) -> Table[User]:
        """Instantiate a table."""
        url = "/"
        if qstring:
            url += "?" + urlencode(qstring)
        request = RequestFactory().get(url)
        if queryset is None:
            queryset = User.objects.all()
        if table_class is None:
            table_class = self.get_table_class()
        return table_class(
            request=request,
            object_list=queryset,
            prefix=prefix,
            default_column=default_column,
        )

    def _column(
        self, name: str, qstring: dict[str, str] | None = None
    ) -> BoundColumn[User]:
        """Return a column from the test table."""
        table = self._table(qstring=qstring)
        col = table.columns[name]
        self.assertEqual(col.table, table)
        return col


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
            user = Column("User", ordering="username")
            email = Column("Email", ordering="email")
            test = Column("Test")
            default_column = "user"

        return _Table

    def test_declarative(self) -> None:
        """Test declarative column definition."""

        class _Table(Table[User]):
            user = Column("User", ordering="username")
            default_column = "user"

        self.assertEqual(list(_Table.column_definitions.keys()), ["user"])

        table = self._table(table_class=_Table)
        self.assertIs(table.model, User)
        self.assertEqual(list(table.columns.keys()), ["user"])
        col = table.columns["user"]
        assert col.ordering is not None
        self.assertEqual(col.name, "user")
        self.assertEqual(col.title, "User")
        self.assertEqual(list(col.ordering.options.keys()), ["asc", "desc"])

    def test_declarative_aliased(self) -> None:
        """Test declarative column definition with an aliased name."""

        class _Table(Table[User]):
            type_ = Column("Type", ordering="username", name="type")
            default_column = "type"

        self.assertEqual(list(_Table.column_definitions.keys()), ["type"])

        table = self._table(table_class=_Table)
        self.assertEqual(list(table.columns.keys()), ["type"])
        col = table.columns["type"]
        assert col.ordering is not None
        self.assertEqual(col.name, "type")
        self.assertEqual(col.title, "Type")
        self.assertEqual(list(col.ordering.options.keys()), ["asc", "desc"])

    def test_declarative_inherited(self) -> None:
        """Test declarative column inherited from base classes."""

        class _Base(Table[User]):
            name = Column("Name")

        class _Derived(_Base):
            email = Column("Email")

        self.assertEqual(list(_Base.column_definitions), ["name"])
        self.assertEqual(list(_Derived.column_definitions), ["name", "email"])

    def test_declarative_non_table_base(self) -> None:
        """Test declarative column inherited from base classes."""

        class Mixin:
            pass

        class _Base(Table[User]):
            name = Column("Name")

        class _Derived(Mixin, _Base):
            email = Column("Email")

        self.assertEqual(list(_Base.column_definitions), ["name"])
        self.assertEqual(list(_Derived.column_definitions), ["name", "email"])

    def test_declarative_multiple_inheritance(self) -> None:
        """Test declarative column inherited from base classes."""

        class _Base1(Table[User]):
            name = Column("Name")

        class _Base2(Table[User]):
            status = Column("Status")

        class _Derived(_Base1, _Base2):
            email = Column("Email")

        self.assertEqual(list(_Base1.column_definitions), ["name"])
        self.assertEqual(list(_Base2.column_definitions), ["status"])
        self.assertEqual(
            list(_Derived.column_definitions), ["name", "status", "email"]
        )

    def test_declarative_filter(self) -> None:
        """Test declarative table filters."""

        class _Table(Table[User]):
            user = Column("User", ordering="username")
            filter_username = FilterText("User")
            default_column = "user"

        self.assertEqual(list(_Table.filter_definitions.keys()), ["username"])

        table = self._table(table_class=_Table)
        self.assertEqual(list(table.filters.options.keys()), ["username"])
        flt = table.filters.options["username"]
        self.assertEqual(flt.name, "username")
        self.assertEqual(flt.label, "User")

    def test_declarative_filter_prefix(self) -> None:
        """Declarative filter members must start with ``filter_``."""
        with self.assertRaisesRegex(
            ImproperlyConfigured,
            r"f_username = FilterText\(…\): assigned name"
            r" does not start with 'filter_'",
        ):

            class _Table(Table[User]):
                user = Column("User", ordering="username")
                f_username = FilterText("User")
                default_column = "user"

    def test_mandate_queryset(self) -> None:
        """Table needs a QuerySet for object_list."""
        table_class = self.get_table_class()
        with self.assertRaisesRegex(
            ImproperlyConfigured,
            r"Table cannot work with an object_list of class list,"
            r" only with QuerySets",
        ):
            table_class(
                request=RequestFactory().get("/"),
                object_list=list(User.objects.all()),
            )

    def test_resolve_order(self) -> None:
        """Test _resolve_order."""
        t = self._table()
        col_user = t.columns["user"]
        col_email = t.columns["email"]
        assert col_user.ordering is not None
        assert col_email.ordering is not None

        for order, exp_col, exp_sort in (
            ("user", col_user, col_user.ordering.options["asc"]),
            ("-user", col_user, col_user.ordering.options["desc"]),
            ("user.asc", col_user, col_user.ordering.options["asc"]),
            ("user.desc", col_user, col_user.ordering.options["desc"]),
            ("email", col_email, col_email.ordering.options["asc"]),
            ("-email", col_email, col_email.ordering.options["desc"]),
            ("email.asc", col_email, col_email.ordering.options["asc"]),
            ("email.desc", col_email, col_email.ordering.options["desc"]),
            ("foo", None, None),
            ("-foo", None, None),
            ("foo.asc", None, None),
            ("user.foo", None, None),
            ("-user.asc", None, None),
        ):
            with self.subTest(order=order):
                col, sort = t._resolve_order(order)
                self.assertEqual(col, exp_col)
                self.assertEqual(sort, exp_sort)

    def test_resolve_order_nonstandard_sort(self) -> None:
        """Test _resolve_order."""

        class _Table(Table[User]):
            user = Column(
                "User",
                ordering=Ordering(test=Sort("-username", "Label")),
            )
            default_column = "user.test"

        t = self._table(table_class=_Table)
        col_user = t.columns["user"]
        assert col_user.ordering is not None

        for order, exp_col, exp_sort in (
            ("user", col_user, col_user.ordering.options["test"]),
            ("-user", None, None),
            ("user.asc", None, None),
            ("user.desc", None, None),
            ("user.test", col_user, col_user.ordering.options["test"]),
        ):
            with self.subTest(order=order):
                col, sort = t._resolve_order(order)
                self.assertEqual(col, exp_col)
                self.assertEqual(sort, exp_sort)

    def test_default_column(self) -> None:
        """Test with default ordering."""
        t = self._table()
        col = t.columns["user"]
        assert col.ordering is not None
        self.assertEqual(t.default_column, "user")
        self.assertEqual(t.current_column, col)
        self.assertEqual(col.ordering.current, col.ordering.options["asc"])
        self.assertQuerySetEqual(
            t.rows, list(User.objects.order_by("username"))
        )

    def test_default_column_in_constructor(self) -> None:
        """Test default ordering set in constructor."""
        t = self._table(default_column="email")
        col = t.columns["email"]
        assert col.ordering is not None
        self.assertEqual(t.default_column, "email")
        self.assertEqual(t.current_column, col)
        self.assertEqual(col.ordering.current, col.ordering.options["asc"])
        self.assertQuerySetEqual(t.rows, list(User.objects.order_by("email")))

    def test_default_column_in_constructor_desc(self) -> None:
        """Test default ordering set in constructor, descending."""
        t = self._table(default_column="-email")
        col = t.columns["email"]
        assert col.ordering is not None
        self.assertEqual(t.default_column, "-email")
        self.assertEqual(t.current_column, col)
        self.assertEqual(col.ordering.current, col.ordering.options["desc"])
        self.assertQuerySetEqual(t.rows, list(User.objects.order_by("-email")))

    def test_default_column_in_constructor_explicit_asc(self) -> None:
        """Test default ordering set in constructor, explicit ascending."""
        t = self._table(default_column="email.asc")
        col = t.columns["email"]
        assert col.ordering is not None
        self.assertEqual(t.default_column, "email.asc")
        self.assertEqual(t.current_column, col)
        self.assertEqual(col.ordering.current, col.ordering.options["asc"])
        self.assertQuerySetEqual(t.rows, list(User.objects.order_by("email")))

    def test_default_column_in_constructor_explicit_desc(self) -> None:
        """Test default ordering set in constructor, explicit descending."""
        t = self._table(default_column="user.asc")
        col = t.columns["user"]
        assert col.ordering is not None
        self.assertEqual(t.default_column, "user.asc")
        self.assertEqual(t.current_column, col)
        self.assertEqual(col.ordering.current, col.ordering.options["asc"])
        self.assertQuerySetEqual(
            t.rows, list(User.objects.order_by("username"))
        )

    def test_select_column_invalid_name(self) -> None:
        """An invalid column in query string defaults to default ordering."""
        t = self._table(qstring={"order": "does-not-exist"})
        col = t.columns["user"]
        assert col.ordering is not None
        self.assertEqual(t.current_column, col)
        self.assertEqual(col.ordering.current, col.ordering.options["asc"])
        self.assertQuerySetEqual(
            t.rows, list(User.objects.order_by("username"))
        )

    def test_select_column_invalid_sort(self) -> None:
        """An invalid column in query string defaults to default ordering."""
        t = self._table(qstring={"order": "user:foo"})
        col = t.columns["user"]
        assert col.ordering is not None
        self.assertEqual(t.current_column, col)
        self.assertEqual(col.ordering.current, col.ordering.options["asc"])
        self.assertQuerySetEqual(
            t.rows, list(User.objects.order_by("username"))
        )

    def test_select_column(self) -> None:
        """The columns that are not selected have sort set to None."""
        t = self._table(qstring={"order": "user"})
        col = t.columns["user"]
        assert col.ordering is not None
        self.assertEqual(col.ordering.current, col.ordering.options["asc"])

    def test_select_column_not_current(self) -> None:
        """The columns that are not selected have sort set to None."""
        t = self._table(qstring={"order": "user"})
        col = t.columns["email"]
        assert col.ordering is not None
        self.assertIsNone(col.ordering.current)

    def test_order_by_no_ordering_column(self) -> None:
        """Selecting a non-orderable column falls back to default."""
        t = self._table(qstring={"order": "test"})
        col = t.columns["user"]
        assert col.ordering is not None
        self.assertEqual(t.current_column, col)
        self.assertEqual(col.ordering.current, col.ordering.options["asc"])

    def test_missing_default_column(self) -> None:
        """Test with no default ordering."""

        class _Table(Table[User]):
            """Table with default ordering not set."""

            user = Column("User", ordering="username")

        with self.assertRaisesRegex(
            ImproperlyConfigured,
            r"default_column not set in class or constructor arguments,"
            r" and not set in init\(\)",
        ):
            self._table(table_class=_Table, queryset=User.objects.all())

    def test_invalid_default_column(self) -> None:
        """Test with no default ordering."""
        with self.assertRaisesRegex(
            ImproperlyConfigured,
            r"default_column 'does-not-exist'"
            r" does not match available columns and sort types",
        ):
            self._table(
                queryset=User.objects.all(), default_column="does-not-exist"
            )

    def test_invalid_default_column_sort(self) -> None:
        """Test with no default ordering."""
        with self.assertRaisesRegex(
            ImproperlyConfigured,
            r"default_column 'user:foo'"
            r" does not match available columns and sort types",
        ):
            self._table(queryset=User.objects.all(), default_column="user:foo")
