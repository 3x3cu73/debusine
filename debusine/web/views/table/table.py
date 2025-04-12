# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tabular presentation of QuerySets."""

from functools import cached_property
from typing import Generic, TYPE_CHECKING, TypeVar, cast

from django.core.exceptions import ImproperlyConfigured
from django.db.models import Model, QuerySet
from django.db.models.expressions import OrderBy
from django.http import HttpRequest

from debusine.web.views.table.columns import Column, ColumnState
from debusine.web.views.table.ordering import OrderBys, Ordering, order_by_tuple

if TYPE_CHECKING:
    from django.core.paginator import _SupportsPagination

    from debusine.web.views.table.paginator import Paginator

    _SupportsPagination  # fake usage for vulture

M = TypeVar("M", bound=Model)


class Table(Generic[M]):
    """Definition of a tabular presentation of a QuerySet."""

    object_list: "_SupportsPagination[M]"
    columns: dict[str, Column]
    default_ordering: tuple[OrderBy, ...]
    template_name: str | None = None

    # TODO: declarative column definition?

    def __init__(
        self,
        request: HttpRequest,
        object_list: "_SupportsPagination[M]",
        *,
        prefix: str = "",
        default_ordering: OrderBys | None = None,
    ) -> None:
        """
        Build the table definition.

        :param request: the current request object
        :param object_list: the queryset to present
        :param prefix: the query string prefix for paginator arguments (set
                       this if you paginate multiple object lists in the same
                       page)
        :param default_ordering: ordering to apply when no column is selected
                                 for sorting (empty tuple for no ordering)
        """
        self.request = request
        self.object_list = object_list
        self.prefix = prefix
        if default_ordering is not None:
            self.set_default_ordering(default_ordering)
        self.columns = {}
        self.init()
        self.post_init()

    def init(self) -> None:
        """
        Set up Table attributes.

        This function does nothing by default, and can be overridden by
        subclasses to customize the paginator for their specific use.
        """
        pass

    def post_init(self) -> None:
        """Finish setting up after the table definition is complete."""
        if getattr(self, "default_ordering", None) is None:
            raise ImproperlyConfigured(
                "default_ordering not set in class or constructor arguments,"
                " and not set in init()"
            )

        if self.current_column:
            ascending = self.request.GET.get(f"{self.prefix}asc", "1") != "0"
            self.current_column.state = (
                ColumnState.ASCENDING if ascending else ColumnState.DESCENDING
            )

    def __getitem__(self, name: str) -> Column:
        """Get a column by name."""
        return self.columns[name]

    @cached_property
    def current_column(self) -> Column | None:
        """Return the column selected for sorting (if any)."""
        if current_column_name := self.request.GET.get(f"{self.prefix}order"):
            return self.columns.get(current_column_name)
        return None

    def get_paginator(
        self,
        per_page: int,
        *,
        orphans: int = 0,
        allow_empty_first_page: bool = True,
    ) -> "Paginator[M]":
        """Return the Paginator for this table."""
        from debusine.web.views.table.paginator import Paginator

        return Paginator(
            self,
            per_page=per_page,
            orphans=orphans,
            allow_empty_first_page=allow_empty_first_page,
        )

    def set_default_ordering(self, ordering: OrderBys) -> None:
        """Set the default ordering."""
        self.default_ordering = order_by_tuple(ordering)

    def add_column(
        self, name: str, title: str, ordering: Ordering | None = None
    ) -> Column:
        """Add a column definition."""
        self.columns[name] = col = Column(
            self,
            name=name,
            title=title,
            ordering=ordering,
        )
        return col

    @cached_property
    def rows(self) -> QuerySet[M, M]:
        """Return the queryset sorted as the user requested."""
        queryset: QuerySet[M, M] = cast(QuerySet[M, M], self.object_list)
        if self.current_column is None:
            if not self.default_ordering:
                return queryset
            else:
                return queryset.order_by(*self.default_ordering)

        if ordering := self.current_column.ordering:
            if self.current_column.state == ColumnState.ASCENDING:
                return queryset.order_by(*ordering.asc)
            else:
                return queryset.order_by(*ordering.desc)
        else:
            return queryset
