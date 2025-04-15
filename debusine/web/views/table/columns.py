# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Pagination support widgets."""

from enum import StrEnum
from functools import cached_property
from typing import (
    Any,
    Generic,
    NamedTuple,
    TYPE_CHECKING,
    TypeVar,
    Union,
    assert_never,
)

from django.db.models import Model, QuerySet
from django.template.context import Context

from debusine.web.views.base import Widget

if TYPE_CHECKING:
    from django.core.paginator import _SupportsPagination

    from debusine.web.views.table.ordering import OrderBys, Ordering
    from debusine.web.views.table.table import Table

    _SupportsPagination  # fake usage for vulture


M = TypeVar("M", bound=Model)


class ColumnType(StrEnum):
    """Supported column types."""

    STRING = "string"
    NUMBER = "number"
    DATETIME = "datetime"


class ColumnState(StrEnum):
    """Activity state of a column."""

    INACTIVE = "inactive"
    ASCENDING = "ascending"
    DESCENDING = "descending"


class IconSet(NamedTuple):
    """Names for sorting icons."""

    ascending: str
    descending: str


class Column:
    """A table column definition."""

    #: Column name
    name: str
    #: Column title
    title: str
    #: Ordering
    ordering: Union["Ordering", None]
    #: Data type
    ctype: ColumnType

    def __init__(
        self,
        title: str,
        *,
        ordering: Union["Ordering", "OrderBys", None] = None,
        name: str | None = None,
        ctype: ColumnType = ColumnType.STRING,
    ) -> None:
        """Store arguments in the Column object for rendering."""
        from debusine.web.views.table.ordering import Ordering, order_by_tuple

        if name is not None:
            self.name = name
        self.title = title
        match ordering:
            case Ordering() | None:
                self.ordering = ordering
            case _:
                self.ordering = Ordering(order_by_tuple(ordering))
        self.ctype = ctype


class StringColumn(Column):
    """A table column that sorts alphabetically."""

    def __init__(
        self,
        title: str,
        *,
        ordering: Union["Ordering", "OrderBys", None] = None,
        name: str | None = None,
    ) -> None:
        """Set default ctype to STRING."""
        return super().__init__(
            title, ordering=ordering, name=name, ctype=ColumnType.STRING
        )


class NumberColumn(Column):
    """A table column that sorts numerically."""

    def __init__(
        self,
        title: str,
        *,
        ordering: Union["Ordering", "OrderBys", None] = None,
        name: str | None = None,
    ) -> None:
        """Set default ctype to NUMBER."""
        return super().__init__(
            title, ordering=ordering, name=name, ctype=ColumnType.NUMBER
        )


class DateTimeColumn(Column):
    """A table column that sorts as datetime."""

    def __init__(
        self,
        title: str,
        *,
        ordering: Union["Ordering", "OrderBys", None] = None,
        name: str | None = None,
    ) -> None:
        """Set default ctype to DATETIME."""
        return super().__init__(
            title, ordering=ordering, name=name, ctype=ColumnType.DATETIME
        )


class BoundColumn(Widget, Generic[M]):
    """An instantiated table column."""

    def __init__(self, column: Column, table: "Table[Any]") -> None:
        """Store arguments in the Column object for rendering."""
        self.column = column
        self.table = table
        self.state: ColumnState = ColumnState.INACTIVE

    @property
    def name(self) -> str:
        """Return the column name."""
        return self.column.name

    @property
    def title(self) -> str:
        """Return the column title."""
        return self.column.title

    @property
    def ordering(self) -> Union["Ordering", None]:
        """Return the column ordering."""
        return self.column.ordering

    @cached_property
    def iconset(self) -> IconSet:
        """Get the ascending/descending icon names."""
        match self.column.ctype:
            case ColumnType.STRING:
                return IconSet("sort-alpha-down", "sort-alpha-up-alt")
            case ColumnType.NUMBER:
                return IconSet("sort-numeric-down", "sort-numeric-up-alt")
            case ColumnType.DATETIME:
                return IconSet("sort-numeric-down", "sort-numeric-up-alt")
            case _ as unreachable:
                assert_never(unreachable)

    def has_ordering(self) -> bool:
        """Check if this column can sort rows."""
        return self.column.ordering is not None

    @cached_property
    def query_asc(self) -> str:
        """Return the query string for sorting by this column (ascending)."""
        query = self.table.request.GET.copy()
        query[f"{self.table.prefix}order"] = self.column.name
        query[f"{self.table.prefix}asc"] = "1"
        return query.urlencode()

    @cached_property
    def query_desc(self) -> str:
        """Return the query string for sorting by this column (descending)."""
        query = self.table.request.GET.copy()
        query[f"{self.table.prefix}order"] = self.column.name
        query[f"{self.table.prefix}asc"] = "0"
        return query.urlencode()

    def order_queryset(self, queryset: QuerySet[M, M]) -> QuerySet[M, M]:
        """Order a queryset."""
        if self.column.ordering is None:
            return queryset
        if self.state == ColumnState.DESCENDING:
            return queryset.order_by(*self.column.ordering.desc)
        else:
            return queryset.order_by(*self.column.ordering.asc)

    def render(self, context: Context) -> str:
        """Render the column header."""
        assert context.template is not None
        template = context.template.engine.get_template(
            "web/_table_column_header.html"
        )
        ctx = {"column": self, "current": self.state != ColumnState.INACTIVE}
        match self.state:
            case ColumnState.INACTIVE:
                ctx["icon"] = self.iconset.ascending
                ctx["tooltip"] = "Sort ascending"
                ctx["action"] = self.query_asc
            case ColumnState.ASCENDING:
                ctx["icon"] = self.iconset.ascending
                ctx["tooltip"] = "Sort descending"
                ctx["action"] = self.query_desc
            case ColumnState.DESCENDING:
                ctx["icon"] = self.iconset.descending
                ctx["tooltip"] = "Sort ascending"
                ctx["action"] = self.query_asc
            case _ as unreachable:
                assert_never(unreachable)

        with context.update(ctx):
            return template.render(context)
