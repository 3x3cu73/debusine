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
from typing import Any, ClassVar, Generic, TYPE_CHECKING, TypeVar, cast

from django.core.exceptions import ImproperlyConfigured
from django.db.models import Model, QuerySet
from django.http import HttpRequest

from debusine.web.views.table.columns import BoundColumn, Column, SortOption

if TYPE_CHECKING:
    from django.core.paginator import _SupportsPagination

    from debusine.web.views.table.paginator import Paginator

    _SupportsPagination  # fake usage for vulture

M = TypeVar("M", bound=Model)


class Table(Generic[M]):
    """Definition of a tabular presentation of a QuerySet."""

    column_definitions: ClassVar[dict[str, Column]]
    object_list: "_SupportsPagination[M]"
    columns: dict[str, BoundColumn[M]]
    default_column: str
    template_name: str | None = None
    #: The column selected for sorting
    current_column: BoundColumn[M]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Collect column definitions."""
        super().__init_subclass__(**kwargs)
        # We cannot use inspect.getmembers as it sorts results by name
        column_definitions: dict[str, Column] = {}

        # Add definitions from base classes
        for base in cls.__bases__:
            if not issubclass(base, Table):
                continue
            column_definitions.update(getattr(base, "column_definitions", {}))

        # Add definitions from class dict
        for name, column in cls.__dict__.items():
            if not isinstance(column, Column):
                continue

            # Set the default name
            if not hasattr(column, "name"):
                column.name = name
            column_definitions[column.name] = column
        cls.column_definitions = column_definitions

    def __init__(
        self,
        request: HttpRequest,
        object_list: "_SupportsPagination[M]",
        *,
        prefix: str = "",
        default_column: str | None = None,
    ) -> None:
        """
        Build the table definition.

        :param request: the current request object
        :param object_list: the queryset to present
        :param prefix: the query string prefix for paginator arguments (set
                       this if you paginate multiple object lists in the same
                       page)
        :param default_column: name of the default column to use for sorting.
                               Prefix with '-' to make it descending. Use
                               ``colname.sortname`` to specify the sort option
                               by name.
        """
        self.request = request
        self.object_list = object_list
        self.prefix = prefix
        self.columns = {}
        self.init()
        # Override definition default with user-provided column name
        if default_column is not None:
            self.default_column = default_column
        self._post_init()

    def init(self) -> None:
        """
        Set up Table attributes.

        This function does nothing by default, and can be overridden by
        subclasses to customize the paginator for their specific use.
        """
        # Instantiate declaratively defined columns
        for name, column in self.column_definitions.items():
            self.columns[name] = BoundColumn(column, self)

    def _post_init(self) -> None:
        """Finish setting up after the table definition is complete."""
        if getattr(self, "default_column", None) is None:
            raise ImproperlyConfigured(
                "default_column not set in class or constructor arguments,"
                " and not set in init()"
            )

        self._init_current_column()

    def _resolve_order(
        self, order: str
    ) -> tuple[BoundColumn[M], SortOption] | tuple[None, None]:
        """Resolve an order string from query string or default_column."""
        if order.startswith("-"):
            if col := self.columns.get(order[1:]):
                if col.sort_options and (sort := col.sort_options.get("desc")):
                    return col, sort
        elif "." not in order:
            if col := self.columns.get(order):
                if col.sort_options:
                    return col, next(iter(col.sort_options.values()))
        else:
            colname, sortname = order.split(".", 1)
            if col := self.columns.get(colname):
                if col.sort_options and (
                    sort := col.sort_options.get(sortname)
                ):
                    return col, sort
        return None, None

    def _init_current_column(self) -> None:
        """
        Get the current ordering as (column_name, sort_name).

        Use self.default_column if none is provided by query string.
        """
        if order := self.request.GET.get(f"{self.prefix}order"):
            col, sort = self._resolve_order(order)
            if col is not None and sort is not None:
                sort.active = True
                col.sort = sort
                self.current_column = col
                return

        col, sort = self._resolve_order(self.default_column)
        if col is not None and sort is not None:
            sort.active = True
            col.sort = sort
            self.current_column = col
            return

        raise ImproperlyConfigured(
            f"default_column {self.default_column!r}"
            " does not match available columns and sort types"
        )

    def __getitem__(self, name: str) -> BoundColumn[M]:
        """Get a column by name."""
        return self.columns[name]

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

    @cached_property
    def rows(self) -> QuerySet[M, M]:
        """Return the queryset sorted as the user requested."""
        queryset: QuerySet[M, M] = cast(QuerySet[M, M], self.object_list)
        return self.current_column.order_queryset(queryset)
