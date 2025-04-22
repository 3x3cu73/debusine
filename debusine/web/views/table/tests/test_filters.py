# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for table filters."""

import re

from django.core.exceptions import FieldError, ImproperlyConfigured
from django.db.models import Q
from django.forms import modelform_factory

from debusine.db.models import User
from debusine.test.django import TestCase
from debusine.web.views.table import (
    Column,
    FilterField,
    FilterSelectOne,
    FilterText,
    Table,
)
from debusine.web.views.table.filters import (
    BoundFilterField,
    BoundFilterSelectOne,
    SelectOption,
)
from debusine.web.views.table.tests.test_table import TableTestCase


class FilterTextTests(TestCase):
    """Tests for :py:class:`FilterText`."""

    @classmethod
    def setUpTestData(cls) -> None:
        """Initialize class data."""
        super().setUpTestData()
        cls.playground.create_user("foo")
        cls.playground.create_user("foobar")
        cls.playground.create_user("bar")

    def test_metadata_default(self) -> None:
        """Test defaults for field metadata."""
        f = FilterText("User")
        f.name = "username"
        self.assertEqual(f.label, "User")
        self.assertEqual(f.q_field, "username__contains")
        self.assertEqual(f.template_name, "web/_table_filter_text.html")
        self.assertIsNone(f.icon)
        self.assertIsNone(f.placeholder)

    def test_metadata_full(self) -> None:
        """Test field metadata."""
        f = FilterText(
            "User",
            q_field="username__in",
            icon="icon",
            placeholder="placeholder",
            template_name="test.html",
        )
        self.assertEqual(f.label, "User")
        self.assertEqual(f.icon, "icon")
        self.assertEqual(f.template_name, "test.html")
        self.assertEqual(f.q_field, "username__in")
        self.assertEqual(f.placeholder, "placeholder")

    def test_filter_queryset(self) -> None:
        """Test filter_queryset."""
        f = FilterText("User")
        f.name = "username"
        for value, expected in (
            ("foo", ["foo", "foobar"]),
            ("bar", ["foobar", "bar"]),
            ("barfoo", []),
        ):
            with self.subTest(value=value):
                self.assertCountEqual(
                    [
                        u.username
                        for u in f.filter_queryset(User.objects.all(), value)
                    ],
                    expected,
                )


class FilterSelectOneTests(TestCase):
    """Tests for :py:class:`FilterSelectOne`."""

    def test_metadata_default(self) -> None:
        """Test defaults for field metadata."""
        f = FilterSelectOne(
            "User",
        )
        self.assertEqual(f.label, "User")
        self.assertEqual(f.template_name, "web/_table_filter_select_one.html")
        self.assertEqual(f.options, ())
        self.assertIsNone(f.icon)

    def test_metadata_full(self) -> None:
        """Test field metadata."""
        option = SelectOption("test", "Test", Q(username="test"), "icon")
        f = FilterSelectOne(
            "User",
            icon="icon",
            template_name="test.html",
            options=[option],
        )
        self.assertEqual(f.label, "User")
        self.assertEqual(f.icon, "icon")
        self.assertEqual(f.template_name, "test.html")
        self.assertEqual(f.options, [option])

    def test_filter_queryset(self) -> None:
        """Test filter_queryset."""
        f = FilterSelectOne("User")
        with self.assertRaisesRegex(
            ImproperlyConfigured,
            r"FilterSelectOne should have bound_class"
            r" set to a BoundFilterSelect",
        ):
            f.filter_queryset(User.objects.all(), "test")


class FilterFieldTests(TestCase):
    """Tests for :py:class:`FilterField`."""

    @classmethod
    def setUpTestData(cls) -> None:
        """Initialize class data."""
        super().setUpTestData()
        cls.playground.create_user("foo")
        cls.playground.create_user("foobar")
        cls.playground.create_user("bar")

    def test_metadata_default(self) -> None:
        """Test defaults for field metadata."""
        f = FilterField()
        f.name = "username"
        self.assertEqual(f.label, "")
        self.assertEqual(f.template_name, "web/_table_filter_form_field.html")
        self.assertEqual(f.q_field, "username__contains")
        self.assertIsNone(f.icon)

    def test_metadata_full(self) -> None:
        """Test field metadata."""
        f = FilterField("Test", "testicon", q_field="test")
        f.name = "username"
        self.assertEqual(f.label, "Test")
        self.assertEqual(f.template_name, "web/_table_filter_form_field.html")
        self.assertEqual(f.q_field, "test")
        self.assertEqual(f.icon, "testicon")

    def test_filter_queryset(self) -> None:
        """Test filter_queryset."""
        f = FilterField()
        f.name = "username"
        self.assertCountEqual(
            [u.username for u in f.filter_queryset(User.objects.all(), "bar")],
            ["foobar", "bar"],
        )


class BoundFilterTests(TableTestCase):
    """Tests for :py:class:`BoundFilter`."""

    @classmethod
    def setUpTestData(cls) -> None:
        """Initialize class data."""
        super().setUpTestData()
        cls.playground.create_user("foo")
        cls.playground.create_user("foobar")
        cls.playground.create_user("bar")

    def get_table_class(self) -> type[Table[User]]:
        class _Table(Table[User]):
            user = Column("User", ordering="username")
            filter_user1 = FilterText("Username", q_field="username__contains")
            filter_user2 = FilterSelectOne("User")
            default_column = "user"

        return _Table

    def test_members(self) -> None:
        """Test object members."""
        table = self._table()
        f = table.filters["user1"]
        self.assertIs(f.filter, table.__class__.filter_definitions["user1"])
        self.assertIs(f.filters, table.filters)
        self.assertEqual(f.filter_prefix, "filter-user1")
        self.assertEqual(f.value, "")
        self.assertFalse(f.active)
        self.assertEqual(f.qs_remove, "")
        self.assertEqual(f.base_filter_args, [])
        self.assertEqual(f.name, "user1")
        self.assertEqual(f.label, "Username")
        self.assertIsNone(f.icon)
        self.assertEqual(f.get_context_data(), {"filter": f})

    def test_table_prefix(self) -> None:
        """Ensure BoundFilter honors table_prefix."""
        table = self._table(prefix="test")
        f = table.filters["user1"]
        self.assertEqual(f.filter_prefix, "test-filter-user1")

    def test_format_value(self) -> None:
        table = self._table()
        f = table.filters["user1"]
        for value, expected in (
            (42, "42"),
            ("foo", "foo"),
            (None, ""),
            (["foo", "bar"], "foo, bar"),
        ):
            f.value = value
            self.assertEqual(f.format_value(), expected)

    def test_preserve_order(self) -> None:
        """Ensure BoundFilter query string handling preserves ordering."""
        table = self._table(qstring={"order": "user"})
        f = table.filters["user1"]
        self.assertEqual(f.qs_remove, "order=user")
        self.assertEqual(f.base_filter_args, [("order", "user")])

    def test_preserve_other_filters(self) -> None:
        """Ensure BoundFilter query string handling preserves other filterse."""
        table = self._table(
            qstring={
                "order": "user",
                "filter-user1": "foo",
                "filter-user2": "bar",
            }
        )
        f = table.filters["user1"]
        self.assertEqual(f.qs_remove, "order=user&filter-user2=bar")
        self.assertEqual(
            f.base_filter_args, [("order", "user"), ("filter-user2", "bar")]
        )

    def test_add_option(self) -> None:
        """BoundFilter.add_option refuses to work."""
        table = self._table(
            qstring={
                "order": "user",
                "filter-user1": "foo",
                "filter-user2": "bar",
            }
        )
        f = table.filters["user1"]
        with self.assertRaisesRegex(
            ImproperlyConfigured,
            "add_option called on a field that does not support options.",
        ):
            f.add_option("test", "Test", Q(username="test"))

    def test_filter_queryset(self) -> None:
        """Test :py:func:`filter_queryset`."""
        table = self._table(qstring={"filter-user1": "foo"})
        f = table.filters["user1"]
        self.assertCountEqual(
            [u.username for u in f.filter_queryset(User.objects.all())],
            ["foo", "foobar"],
        )

    def test_render(self) -> None:
        """Test :py:func:`render` on FilterText."""
        table = self._table(qstring={"filter-user1": "testvalue"})
        f = table.filters["user1"]
        tree = self.assertHTMLValid(self.render_widget(f))
        div = self.assertHasElement(tree, "body/div")
        inp = self.assertHasElement(div, "input")
        self.assertEqual(inp.get("name"), f.filter_prefix)
        self.assertEqual(inp.get("value"), "testvalue")


class BoundFilterSelectOneTests(TableTestCase):
    """Tests for :py:class:`BoundFilterSelectOne`."""

    @classmethod
    def setUpTestData(cls) -> None:
        """Initialize class data."""
        super().setUpTestData()
        cls.playground.create_user("foo")
        cls.playground.create_user("foobar")
        cls.playground.create_user("bar")

    def get_table_class(self) -> type[Table[User]]:
        class _Table(Table[User]):
            user = Column("User", ordering="username")
            filter_user1 = FilterText("Username", q_field="username")
            filter_user2 = FilterSelectOne("User")
            filter_user3 = FilterSelectOne(
                "User",
                options=[
                    SelectOption("bar", "Bar", Q(username="bar")),
                ],
            )
            default_column = "user"

            def init(self) -> None:
                super().init()
                self.filters["user2"].add_option(
                    "foo", "Foo", Q(username="foo")
                )
                self.filters["user2"].add_option(
                    "bar", "Bar", Q(username="bar")
                )

        return _Table

    def test_members(self) -> None:
        """Test object members."""
        table = self._table()
        f = table.filters["user2"]
        self.assertIsInstance(f, BoundFilterSelectOne)
        assert isinstance(f, BoundFilterSelectOne)
        self.assertIs(f.filter, table.__class__.filter_definitions["user2"])
        self.assertIs(f.filters, table.filters)
        self.assertEqual(f.filter_prefix, "filter-user2")
        self.assertEqual(f.value, "")
        self.assertFalse(f.active)
        self.assertEqual(f.qs_remove, "")
        self.assertEqual(f.base_filter_args, [])
        self.assertEqual(f.name, "user2")
        self.assertEqual(f.label, "User")
        self.assertIsNone(f.icon)
        self.assertEqual(list(f.options.keys()), ["foo", "bar"])
        self.assertEqual(f.get_context_data(), {"filter": f})

    def test_declarative_options(self) -> None:
        """Test setting filter options declaratively."""
        table = self._table()
        f = table.filters["user3"]
        assert isinstance(f, BoundFilterSelectOne)
        self.assertEqual(list(f.options.keys()), ["bar"])

    def test_filter_queryset(self) -> None:
        """Test :py:func:`filter_queryset`."""
        table = self._table(qstring={"filter-user2": "foo"})
        f = table.filters["user2"]
        self.assertCountEqual(
            [u.username for u in f.filter_queryset(User.objects.all())],
            ["foo"],
        )

    def test_filter_queryset_invalid_value(self) -> None:
        """Test :py:func:`filter_queryset`."""
        table = self._table(qstring={"filter_user2": "does-not-exist"})
        f = table.filters["user2"]
        self.assertCountEqual(
            {u.username for u in f.filter_queryset(User.objects.all())},
            {"_system", "foo", "foobar", "bar"},
        )

    def test_render(self) -> None:
        """Test :py:func:`render` on FilterSelectOne."""
        table = self._table(qstring={"filter-user2": "foo"})
        f = table.filters["user2"]
        self.assertEqual(f.value, "foo")
        self.assertTrue(f.active)
        tree = self.assertHTMLValid(self.render_widget(f))
        div = self.assertHasElement(tree, "body/div")
        select = self.assertHasElement(div, "select")
        self.assertEqual(select.get("name"), f.filter_prefix)
        self.assertEqual(select.option[0].get("value"), "foo")
        self.assertTrue(select.option[0].get("selected"))
        self.assertTextContentEqual(select.option[0], "Foo")
        self.assertEqual(select.option[1].get("value"), "bar")
        self.assertFalse(select.option[1].get("selected"))
        self.assertTextContentEqual(select.option[1], "Bar")


class BoundFilterFieldTests(TableTestCase):
    """Tests for :py:class:`BoundFilterField`."""

    @classmethod
    def setUpTestData(cls) -> None:
        """Initialize class data."""
        super().setUpTestData()
        cls.playground.create_user("foo")
        cls.playground.create_user("foobar")
        cls.playground.create_user("bar")

    def get_table_class(self) -> type[Table[User]]:
        class _Table(Table[User]):
            user = Column("User", ordering="username")
            filter_username = FilterField("Username")
            default_column = "user"

        return _Table

    def test_members(self) -> None:
        """Test object members."""
        table = self._table()
        f = table.filters["username"]
        self.assertIsInstance(f, BoundFilterField)
        assert isinstance(f, BoundFilterField)
        self.assertIs(f.filter, table.__class__.filter_definitions["username"])
        self.assertIs(f.filters, table.filters)
        self.assertEqual(f.filter_prefix, "filter-username")
        self.assertIsNone(f.value)
        self.assertFalse(f.active)
        self.assertEqual(f.qs_remove, "")
        self.assertEqual(f.base_filter_args, [])
        self.assertEqual(f.name, "username")
        self.assertEqual(f.label, "Username")
        self.assertIsNone(f.icon)
        self.assertEqual(f.get_context_data(), {"filter": f})

    def test_invalid_field_name_with_auto_form(self) -> None:
        """Test object members."""

        class _Table(Table[User]):
            user = Column("User", ordering="username")
            filter_mischief = FilterField()
            default_column = "user"

        table = self._table(table_class=_Table)
        f = table.filters["mischief"]
        with self.assertRaisesRegex(
            FieldError,
            re.escape("Unknown field(s) (mischief) specified for User"),
        ):
            f.value

    def test_invalid_field_name_with_custom_form(self) -> None:
        """Test object members."""

        class _Table(Table[User]):
            user = Column("User", ordering="username")
            filter_mischief = FilterField()
            filter_form_class = modelform_factory(User, fields="__all__")
            default_column = "user"

        table = self._table(table_class=_Table)
        f = table.filters["mischief"]
        with self.assertRaisesRegex(
            ImproperlyConfigured,
            r"'mischief' not found in table filter form UserForm."
            r" Available fields: \[.+\]",
        ):
            # Trigger instantiating the form field
            f.label

    def test_filter_queryset(self) -> None:
        """Test :py:func:`filter_queryset`."""
        table = self._table(qstring={"filter-username": "foo"})
        f = table.filters["username"]
        self.assertEqual(f.value, "foo")
        self.assertTrue(f.active)
        self.assertCountEqual(
            [u.username for u in f.filter_queryset(User.objects.all())],
            ["foo", "foobar"],
        )

    def test_render(self) -> None:
        """Test :py:func:`render` on FilterSelectOne."""
        table = self._table(qstring={"filter-username": "foo"})
        f = table.filters["username"]
        self.assertEqual(f.value, "foo")
        self.assertTrue(f.active)
        tree = self.assertHTMLValid(self.render_widget(f))
        div = self.assertHasElement(tree, "body/div")
        inp = self.assertHasElement(div, "input")
        self.assertEqual(inp.get("name"), f.filter_prefix)
        self.assertEqual(inp.get("value"), "foo")


class FiltersTests(TableTestCase):
    """Tests for :py:class:`Filters`."""

    @classmethod
    def setUpTestData(cls) -> None:
        """Initialize class data."""
        super().setUpTestData()
        cls.playground.create_user("foo")
        cls.playground.create_user("foobar")
        cls.playground.create_user("bar")

    def get_table_class(self) -> type[Table[User]]:
        class _Table(Table[User]):
            user = Column("User", ordering="username")
            filter_user1 = FilterText("Username", q_field="username__contains")
            filter_user2 = FilterSelectOne("User")
            default_column = "user"

        return _Table

    def test_filters_fields(self) -> None:
        """Test Filters fields instantiated from Table."""
        table = self._table()
        filters = table.filters
        self.assertIs(filters.table, table)
        self.assertEqual(filters.filter_prefix, "filter")
        self.assertEqual(list(filters.options.keys()), ["user1", "user2"])
        self.assertEqual(filters.qs_clear_filters, "")
        self.assertEqual(filters.non_filter_args, [])
        self.assertTrue(filters)
        self.assertEqual(
            [f.name for f in filters.available], ["user1", "user2"]
        )
        self.assertEqual([f.name for f in filters.active], [])
        self.assertEqual(filters["user1"].name, "user1")
        self.assertEqual(filters["user2"].name, "user2")
        self.assertEqual(filters.get_context_data(), {"filters": filters})

    def test_qs_clear_filters(self) -> None:
        """qs_clear_filters preserves ordering elements."""
        table = self._table(qstring={"order": "user", "filter-user": "test"})
        filters = table.filters
        self.assertEqual(filters.qs_clear_filters, "order=user")
        self.assertEqual(filters.non_filter_args, [("order", "user")])

    def test_qs_clear_filters_table_prefix(self) -> None:
        """qs_clear_filters preserves ordering elements."""
        table = self._table(
            prefix="test",
            qstring={"test-order": "user", "test-filter-user": "test"},
        )
        filters = table.filters
        self.assertEqual(filters.filter_prefix, "test-filter")
        self.assertEqual(filters.qs_clear_filters, "test-order=user")
        self.assertEqual(filters.non_filter_args, [("test-order", "user")])

    def test_form_default(self) -> None:
        """Test autogenerating a filter form."""

        class _Table(Table[User]):
            user = Column("User", ordering="username")
            filter_username = FilterField()
            default_column = "user"

        table = self._table(table_class=_Table)
        form = table.filters.form
        self.assertCountEqual(
            form.fields.keys(),
            ["username"],
        )

    def test_form_custom(self) -> None:
        """Test autogenerating a filter form."""
        form_class = modelform_factory(User, fields=["email", "username"])

        class _Table(Table[User]):
            user = Column("User", ordering="username")
            default_column = "user"
            filter_form_class = form_class

        table = self._table(table_class=_Table)
        form = table.filters.form
        self.assertCountEqual(
            form.fields.keys(),
            [
                "email",
                "username",
            ],
        )

    def test_filter_queryset(self) -> None:
        """Test :py:func:`filter_queryset`."""
        table = self._table(qstring={"filter-user1": "foo"})
        self.assertCountEqual(
            [
                u.username
                for u in table.filters.filter_queryset(User.objects.all())
            ],
            ["foo", "foobar"],
        )

    def test_render(self) -> None:
        """Test :py:func:`render`."""
        table = self._table()
        tree = self.assertHTMLValid(self.render_widget(table.filters))
        div = self.assertHasElement(tree, "body/div")
        menu_ul = self.assertHasElement(div, "div[@class='dropdown']/ul")
        self.assertEqual(
            [self.get_node_text_normalized(li) for li in menu_ul.li],
            ["Username", "User", "", "Reset filters"],
        )
