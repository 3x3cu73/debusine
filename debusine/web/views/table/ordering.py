# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Table ordering definitions."""

from collections.abc import Sequence
from typing import (
    Any,
    Generic,
    TYPE_CHECKING,
    TypeAlias,
    TypeVar,
    assert_never,
    cast,
)

from django.core.exceptions import ImproperlyConfigured
from django.db.models import F, Model, QuerySet
from django.db.models.expressions import OrderBy
from django.template.context import Context
from django.utils.html import format_html

from debusine.web.views.base import Widget

if TYPE_CHECKING:
    from debusine.web.views.table.columns import BoundColumn

M = TypeVar("M", bound=Model)

OrderBys: TypeAlias = str | F | OrderBy | Sequence[str | F | OrderBy]


def to_order_by(val: str | F | OrderBy) -> OrderBy:
    """Convert the argument to an F-expression if needed."""
    match val:
        case str():
            if val.startswith("-"):
                return F(val[1:]).desc()
            else:
                return F(val).asc()
        case F():
            return val.asc()
        case OrderBy():
            return val
        case _ as unreachable:
            assert_never(unreachable)


def order_by_tuple(arg: OrderBys) -> tuple[OrderBy, ...]:
    """Normalize an argument to a tuple of OrderBy expressions."""
    match arg:
        case str() | F() | OrderBy():
            return (to_order_by(arg),)
        case _:
            return tuple(to_order_by(x) for x in arg)


class Sort:
    """A way to sort a column."""

    #: Django ORM order_by expression
    order_by: tuple[OrderBy, ...]
    #: User-visible label
    label: str
    #: Icon name
    icon: str

    def __init__(
        self, order_by: OrderBys, label: str, icon: str = "sort-alpha-down"
    ):
        """Store sort information."""
        self.order_by = order_by_tuple(order_by)
        self.label = label
        self.icon = icon


class Ordering:
    """OrderBy expression for ascending and descending ordering."""

    #: order_by expressions indexed by ordering name
    options: dict[str, Sort]

    def __init__(
        self,
        asc: Sort | OrderBys | None = None,
        desc: Sort | OrderBys | None = None,
        **kwargs: Sort | OrderBys,
    ) -> None:
        """Parse arguments into Sort instances."""
        self.options = {}
        if asc is not None:
            self.options["asc"] = (
                asc if isinstance(asc, Sort) else self.make_asc(asc)
            )
        if desc is not None:
            self.options["desc"] = (
                desc if isinstance(desc, Sort) else self.make_desc(desc)
            )
        elif asc is not None:
            self.options["desc"] = self.make_desc(
                tuple(
                    cast(OrderBy, x.copy().reverse_ordering())
                    for x in self.options["asc"].order_by
                )
            )
        for name, sort in kwargs.items():
            if not isinstance(sort, Sort):
                raise ImproperlyConfigured(
                    "ordering that isn't 'asc' or 'desc' needs"
                    " to be given as full 'Sort' instances"
                )
            self.options[name] = sort

    def make_asc(self, order_by: OrderBys) -> Sort:
        """Infer details for ascending sorting."""
        return Sort(
            order_by_tuple(order_by), "Alphabetical order", "sort-alpha-down"
        )

    def make_desc(self, order_by: OrderBys) -> Sort:
        """Infer details for descending sorting."""
        return Sort(
            order_by_tuple(order_by),
            "Reverse alphabetical order",
            "sort-alpha-up-alt",
        )


class StringOrdering(Ordering):
    """Sorts strings alphabetically."""


class NumberOrdering(Ordering):
    """Sort numbers."""

    def make_asc(self, order_by: OrderBys) -> Sort:
        """Infer details for ascending sorting."""
        return Sort(
            order_by_tuple(order_by), "Lowest first", "sort-numeric-down"
        )

    def make_desc(self, order_by: OrderBys) -> Sort:
        """Infer details for descending sorting."""
        return Sort(
            order_by_tuple(order_by),
            "Highest first",
            "sort-numeric-up-alt",
        )


class DateTimeOrdering(Ordering):
    """Sort datetimes."""

    def make_asc(self, order_by: OrderBys) -> Sort:
        """Infer details for ascending sorting."""
        return Sort(
            order_by_tuple(order_by), "Oldest first", "sort-numeric-down"
        )

    def make_desc(self, order_by: OrderBys) -> Sort:
        """Infer details for descending sorting."""
        return Sort(
            order_by_tuple(order_by),
            "Newest first",
            "sort-numeric-up-alt",
        )


class BoundSort(Widget, Generic[M]):
    """Instantiated sorting action."""

    def __init__(
        self,
        sort: Sort,
        ordering: "BoundOrdering[M]",
        name: str,
        query_string: str,
    ) -> None:
        """Ordering action bound to a table column."""
        #: Sorting definition
        self.sort = sort
        #: Bound column to sort
        self.ordering = ordering
        #: Codename of this sort option
        self.name: str = name
        #: Django ORM order_by expression
        # order_by: tuple[OrderBy, ...]
        #: URL query string to activate this ordering
        self.query_string: str = query_string
        #: Whether this is the current ordering
        self.active: bool = False

    @property
    def label(self) -> str:
        """Label describing the ordering."""
        return self.sort.label

    @property
    def icon(self) -> str:
        """Icon representing the ordering."""
        return self.sort.icon

    def render(self, context: Context) -> str:  # noqa: U100
        """Render the ordering as a menu entry."""
        return format_html(
            "<a class='dropdown-item{active}' href='?{query_string}'"
            "{aria_current}><i class='bi bi-{icon}'></i> {label}</a>",
            label=self.label,
            icon=self.icon,
            query_string=self.query_string,
            active=" active" if self.active else "",
            aria_current="aria-current='true'" if self.active else "",
        )


class SortIcon(Widget, Generic[M]):
    """Icon to show and change sorting for a column."""

    def __init__(self, ordering: "BoundOrdering[M]") -> None:
        """Build the sort icon."""
        self.ordering = ordering
        #: Current ordering
        self.current: BoundSort[M] | None = self.ordering.current
        #: Ordering activated by clicking on the icon
        self.next: BoundSort[M] | None = None

        if len(self.ordering.options) == 1:
            # Activate the sort option if inactive
            if self.ordering.current is None:
                self.next = next(iter(self.ordering.options.values()))
            else:
                self.next = None
        else:
            # Cycle between available sort options
            cycle = list(self.ordering.options.values())
            if self.ordering.current is None:
                self.next = cycle[0]
            else:
                current = cycle.index(self.ordering.current)
                self.next = cycle[(current + 1) % len(cycle)]

    def get_context_data(self) -> dict[str, Any]:
        """Return context for rendering."""
        return {"current": self.current, "next": self.next}

    def render(self, context: Context) -> str:
        """Render the column header."""
        assert context.template is not None
        template = context.template.engine.get_template(
            "web/_table_column_sort_icon.html"
        )
        with context.update(self.get_context_data()):
            return template.render(context)


class BoundOrdering(Generic[M]):
    """Instantiated column ordering."""

    def __init__(self, ordering: Ordering, column: "BoundColumn[M]") -> None:
        """Ordering bound to a column."""
        self.ordering = ordering
        self.column = column
        #: Currently active sort option (if any)
        self.current: BoundSort[M] | None = None
        #: Available sort options
        self.options: dict[str, BoundSort[M]] = {}
        self.init()

    def init(self) -> None:
        """Initialize sorting."""
        query = self.column.table.request.GET.copy()
        order_field = f"{self.column.table.prefix}order"
        for name, sort in self.ordering.options.items():
            query[order_field] = f"{self.column.name}.{name}"
            self.options[name] = BoundSort(
                sort=sort,
                ordering=self,
                name=name,
                query_string=query.urlencode(),
            )

    def order_queryset(self, queryset: QuerySet[M, M]) -> QuerySet[M, M]:
        """Order a queryset."""
        if self.current is None:
            return queryset
        return queryset.order_by(*self.current.sort.order_by)

    def get_sort_icon(self) -> SortIcon[M]:
        """Return a sort icon for this column ordering."""
        return SortIcon(self)
