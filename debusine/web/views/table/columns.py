# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Pagination support widgets."""

from dataclasses import dataclass
from typing import Any, Generic, TYPE_CHECKING, TypeVar, Union

from django.db.models import Model, QuerySet
from django.db.models.expressions import OrderBy
from django.template.context import Context

from debusine.web.views.base import Widget
from debusine.web.views.table.ordering import (
    DateTimeOrdering,
    NumberOrdering,
    OrderBys,
    Ordering,
    StringOrdering,
)

if TYPE_CHECKING:
    from django.core.paginator import _SupportsPagination

    from debusine.web.views.table.table import Table

    _SupportsPagination  # fake usage for vulture


M = TypeVar("M", bound=Model)


@dataclass
class SortOption:
    """Describe a sorting option for a column."""

    #: Codename of this sort option
    name: str
    #: Icon name
    icon: str
    #: User-visible label
    label: str
    #: Django ORM order_by expression
    order_by: tuple[OrderBy, ...]
    #: URL query string to activate this ordering
    query_string: str = ""
    #: Whether this is the current ordering
    active: bool = False


class Column:
    """A table column definition."""

    #: Default Ordering class to use
    ordering_class: type[Ordering] = Ordering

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
                self.ordering = self.ordering_class(order_by_tuple(ordering))


class StringColumn(Column):
    """A table column that sorts alphabetically."""

    ordering_class: type[Ordering] = StringOrdering


class NumberColumn(Column):
    """A table column that sorts numerically."""

    ordering_class: type[Ordering] = NumberOrdering


class DateTimeColumn(Column):
    """A table column that sorts as datetime."""

    ordering_class: type[Ordering] = DateTimeOrdering


class BoundColumn(Widget, Generic[M]):
    """An instantiated table column."""

    def __init__(self, column: Column, table: "Table[Any]") -> None:
        """Store arguments in the Column object for rendering."""
        self.column = column
        self.table = table
        #: Currently active sort option (if any)
        self.sort: SortOption | None = None
        #: Available sort options
        self.sort_options: dict[str, SortOption] = {}
        self.init_sorting()

    def __str__(self) -> str:
        """Return the column name."""
        return self.name

    def __repr__(self) -> str:
        """Return a debugging representation."""
        return f"BoundColumn({self.name!r})"

    def init_sorting(self) -> None:
        """Initialize sorting."""
        if not self.column.ordering:
            return
        query = self.table.request.GET.copy()
        order_field = f"{self.table.prefix}order"
        for name, sort in self.column.ordering.order_by.items():
            query[order_field] = f"{self.name}.{name}"
            self.sort_options[name] = SortOption(
                name=name,
                icon=sort.icon,
                label=sort.label,
                order_by=sort.order_by,
                query_string=query.urlencode(),
            )

    @property
    def name(self) -> str:
        """Return the column name."""
        return self.column.name

    @property
    def title(self) -> str:
        """Return the column title."""
        return self.column.title

    def order_queryset(self, queryset: QuerySet[M, M]) -> QuerySet[M, M]:
        """Order a queryset."""
        if self.sort is None:
            return queryset
        return queryset.order_by(*self.sort.order_by)

    def get_context_data(self) -> dict[str, Any]:
        """Return context for rendering."""
        ctx: dict[str, Any] = {"column": self}
        if not self.sort_options:
            pass
        elif len(self.sort_options) == 1:
            if self.sort is None:
                ctx["shortcut"] = next(iter(self.sort_options.values()))
        else:
            # Shortcut to cycle between available sort options
            cycle = list(self.sort_options.values())
            if self.sort is None:
                ctx["shortcut"] = cycle[0]
            else:
                current = cycle.index(self.sort)
                ctx["shortcut"] = cycle[(current + 1) % len(cycle)]
        return ctx

    def render(self, context: Context) -> str:
        """Render the column header."""
        assert context.template is not None
        template = context.template.engine.get_template(
            "web/_table_column_header.html"
        )
        with context.update(self.get_context_data()):
            return template.render(context)
