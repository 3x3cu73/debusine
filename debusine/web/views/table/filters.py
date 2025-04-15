# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Table column filtering."""

import abc
from collections.abc import Collection
from functools import cached_property
from typing import Any, Generic, TYPE_CHECKING, TypeVar

from django.db.models import Model, QuerySet
from django.http import QueryDict
from django.template.context import Context

from debusine.web.views.base import Widget
from debusine.web.views.table.declarative import Attribute

if TYPE_CHECKING:
    from debusine.web.views.table.table import Table


M = TypeVar("M", bound=Model)


class Filter(Attribute, abc.ABC):
    """A way of filtering a table."""

    label: str
    icon: str | None
    template_name: str

    def __init__(
        self,
        label: str,
        *,
        name: str | None = None,
        icon: str | None = None,
        template_name: str | None = None,
    ) -> None:
        """Store filter definition."""
        super().__init__(name=name)
        self.label = label
        self.icon = icon
        if template_name is not None:
            self.template_name = template_name

    @abc.abstractmethod
    def filter_queryset(
        self, queryset: QuerySet[M, M], value: str
    ) -> QuerySet[M, M]:
        """Filter the queryset using the given filter value."""


class FilterText(Filter):
    """A filter with a text field."""

    template_name = "web/_table_filter_text.html"
    placeholder: str | None

    def __init__(
        self,
        label: str,
        *,
        field: str,
        placeholder: str | None = None,
        icon: str | None = None,
        template_name: str | None = None,
    ) -> None:
        """Store filter definition."""
        super().__init__(label, icon=icon, template_name=template_name)
        self.field = field
        self.placeholder = placeholder

    def filter_queryset(
        self, queryset: QuerySet[M, M], value: str
    ) -> QuerySet[M, M]:
        """Return unprefixed query string arguments to activate this filter."""
        return queryset.filter(**{f"{self.field}__contains": value})


# class FilterToggle(Filter[M]):
#     """Filter that can be turned on or off."""
#
#     def is_current(self) -> bool:
#         """Check if this field is currently active."""
#         return self.request.GET.get(self.arg_filter, "0") == "1"
#
#     @cached_property
#     def query_toggle(self) -> str:
#         """Return the query string to toggle this filter."""
#         if self.current:
#             return self.query_base
#         else:
#             query = self.request.GET.copy()
#             query[self.arg_filter] = "1"
#             return query.urlencode()

# TODO: checkbox (use select2 for input?)
# TODO: radio buttons (or use a select for input?)


class BoundFilter(Widget, Generic[M]):
    """A Filter bound to a table."""

    def __init__(
        self,
        filter_: Filter,
        filters: "Filters[M]",
    ) -> None:
        """Build from filter and table filters definition."""
        self.filter = filter_
        self.filters = filters
        self.filter_prefix = filters.filter_prefix + self.name
        self.value: str = (
            self.filters.table.request.GET.get(self.filter_prefix) or ""
        )
        self.active: bool = self.value != ""

        # Set up sq_remove
        base_args = QueryDict(mutable=True)
        base_arglist: list[tuple[str, str]] = []
        for key, values in self.filters.table.request.GET.lists():
            if key.startswith(self.filter_prefix):
                continue
            base_args.setlist(key, values)
            for value in values:
                base_arglist.append((key, value))
        #: Query string to remove this filter
        self.qs_remove = base_args.urlencode()
        #: Form arguments for all aspects of this table except this filter
        self.base_filter_args = base_arglist

    @property
    def name(self) -> str:
        """Return the filter name."""
        return self.filter.name

    @property
    def label(self) -> str:
        """Return the filter label."""
        return self.filter.label

    @property
    def icon(self) -> str | None:
        """Return the filter icon, if defined."""
        return self.filter.icon

    def filter_queryset(self, queryset: QuerySet[M, M]) -> QuerySet[M, M]:
        """Filter the queryset."""
        return self.filter.filter_queryset(queryset, self.value)

    def get_context_data(self) -> dict[str, Any]:
        """Get context for widget rendering."""
        ctx = {
            "filter": self,
        }
        return ctx

    def render(self, context: Context) -> str:
        """Render the filter as widget."""
        assert context.template is not None
        template = context.template.engine.get_template(
            self.filter.template_name
        )
        with context.update(self.get_context_data()):
            return template.render(context)


class Filters(Widget, Generic[M]):
    """Filter definitions for a a table."""

    template_name: str = "web/_table_filters.html"

    def __init__(self, table: "Table[M]") -> None:
        """Instantiate for the given table."""
        self.table = table
            "FilterSelectOne should have bound_class"
            " set to a BoundFilterSelectOne"
        #: Prefix for filter query string arguments for this table
        self.filter_prefix: str = f"{self.table.prefix}filter_"

        #: Filters configured for the table
        self.options: dict[str, BoundFilter[M]] = {}

        #: Instantiate filters defined in the table
        for filter_ in table.filter_definitions.values():
            self.options[filter_.name] = BoundFilter(filter_, self)

        # Set up query string related members
        query = QueryDict(mutable=True)
        query_items: list[tuple[str, str]] = []
        for key, values in self.table.request.GET.lists():
            if key.startswith(self.filter_prefix):
                continue
            query.setlist(key, values)
            for value in values:
                query_items.append((key, value))

        #: Query string clearing all filters for this table
        self.qs_clear_filters = query.urlencode()
        self.non_filter_args = query_items

    def __bool__(self) -> bool:
        """Return True if there are filters defined."""
        return bool(self.options)

    @cached_property
    def available(self) -> Collection[BoundFilter[M]]:
        """Return all available filters."""
        return self.options.values()

    @cached_property
    def active(self) -> Collection[BoundFilter[M]]:
        """Return all active filters."""
        return [v for v in self.available if v.active]

    def add(self, filter_: Filter) -> None:
        """Add a new filter."""
        self.options[filter_.name] = BoundFilter(filter_, self)

    def filter_queryset(self, queryset: QuerySet[M, M]) -> QuerySet[M, M]:
        """Filter the queryset using the active filters."""
        for f in self.options.values():
            if f.active:
                queryset = f.filter_queryset(queryset)
        return queryset

    def get_context_data(self) -> dict[str, Any]:
        """Get context for widget rendering."""
        ctx = {
            "filters": self,
        }
        return ctx

    def render(self, context: Context) -> str:
        """Render a form to configure the filter."""
        assert context.template is not None
        template = context.template.engine.get_template(self.template_name)
        with context.update(self.get_context_data()):
            return template.render(context)
