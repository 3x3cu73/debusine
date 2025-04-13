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
from typing import Any, Generic, TYPE_CHECKING, TypeVar, Union, assert_never

from django.db.models import Model, QuerySet
from django.template.context import BaseContext
from django.utils.html import format_html

from debusine.web.views.base import Widget

if TYPE_CHECKING:
    from django.core.paginator import _SupportsPagination

    from debusine.web.views.table.ordering import OrderBys, Ordering
    from debusine.web.views.table.table import Table

    _SupportsPagination  # fake usage for vulture


M = TypeVar("M", bound=Model)


class ColumnState(StrEnum):
    """Activity state of a column."""

    INACTIVE = "inactive"
    ASCENDING = "ascending"
    DESCENDING = "descending"


class Column:
    """A table column definition."""

    #: Column name
    name: str
    #: Column title
    title: str
    #: Ordering
    ordering: Union["Ordering", None]

    def __init__(
        self,
        title: str,
        *,
        ordering: Union["Ordering", "OrderBys", None] = None,
        name: str | None = None,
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

    def render(self, context: BaseContext) -> str:  # noqa: U100
        """Render the column header."""
        if self.column.ordering is None:
            return self.column.title
        match self.state:
            case ColumnState.INACTIVE:
                return format_html(
                    "{title} "
                    "<a href='?{query_asc}' class='order-inactive'>&#9650;</a>"
                    "<a href='?{query_desc}'"
                    " class='order-inactive'>&#9660;</a>",
                    title=self.column.title,
                    query_asc=self.query_asc,
                    query_desc=self.query_desc,
                )
            case ColumnState.ASCENDING:
                return format_html(
                    "{title} "
                    "<span class='order-active'>&#9650;</span>"
                    "<a href='?{query}' class='order-inactive'>"
                    "<span class='arrow'>&#9660;</span></a>",
                    title=self.column.title,
                    query=self.query_desc,
                )
            case ColumnState.DESCENDING:
                return format_html(
                    "{title} "
                    "<a href='?{query}' class='order-inactive'>"
                    "<span class='arrow'>&#9650;</span></a>"
                    "<span class='order-active'>&#9660;</span>",
                    title=self.column.title,
                    query=self.query_asc,
                )
            case _ as unreachable:
                assert_never(unreachable)
