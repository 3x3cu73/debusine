# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine list view paginators."""

from debusine.db.models import CollectionItem, WorkRequest, Worker, WorkerPool
from debusine.db.models.auth import GroupAuditLog, GroupMembership
from debusine.web.views.table import (
    Column,
    DateTimeColumn,
    FilterText,
    NumberColumn,
    Ordering,
    StringColumn,
    Table,
)


class GroupMembershipTable(Table[GroupMembership]):
    """Table set up for Group."""

    name = StringColumn(
        "Name",
        ordering=Ordering(
            asc=["user__username", "role"], desc=["-user__username", "role"]
        ),
    )
    display_name = StringColumn("Display name")
    role = StringColumn(
        "Role",
        ordering=Ordering(
            asc=["role", "user__username"], desc=["-role", "user__username"]
        ),
    )

    template_name = "web/_group_membership-list.html"
    default_column = "role"


class GroupAuditLogTable(Table[GroupAuditLog]):
    """Table set up for GroupAuditLog."""

    date = DateTimeColumn("Date", ordering="created_at")
    actor = StringColumn(
        "User",
        ordering=Ordering(
            asc=["actor__username", "-created_at"],
            desc=["-actor__username", "-created_at"],
        ),
    )
    message = StringColumn("Message")

    template_name = "web/_group_audit_log-list.html"
    default_column = "-date"


# class NoPoolFilter(FilterToggle[Worker]):
#    """Filter static workers only."""
#
#    template_name = "web/_worker-table-static-filter.html"
#
#    def __init__(self) -> None:
#        """Initialize with a query."""
#        super().__init__(name="_static")
#        self.query = Q(worker_pool__isnull=True)
#
#    def get_query(self) -> Q:
#        """Return the query for this filter."""
#        return self.query
#
#
# class PoolFilter(FilterToggle[Worker]):
#    """Filter by worker pool."""
#
#    template_name = "web/_worker-table-pool-filter.html"
#
#    def __init__(self, pk: int, name: str) -> None:
#        """Initialize with a query."""
#        super().__init__(name=name)
#        self.query = Q(worker_pool__id=pk)
#
#    def get_query(self) -> Q:
#        """Return the query for this filter."""
#        return self.query
#
#
# class WorkerStatusFilter(FilterToggle[Worker]):
#    """Filter by status."""
#
#    template_name = "web/_worker-table-status-filter.html"
#
#    def __init__(self, name: str, query: Q) -> None:
#        """Initialize with a query."""
#        super().__init__(name=name)
#        self.query = query
#
#    def get_context_data(self) -> dict[str, Any]:
#        """Add the status name to render."""
#        ctx = super().get_context_data()
#        ctx["status"] = self.name
#        return ctx
#
#    def get_query(self) -> Q:
#        """Return the query for this filter."""
#        return self.query


class WorkerTable(Table[Worker]):
    """Table set up for Worker."""

    type_ = StringColumn("Type", ordering="worker_type", name="type")
    name = StringColumn("Name", ordering="name")
    pool = StringColumn("Pool", ordering="worker_pool")
    last_seen = DateTimeColumn("Last seen", ordering="token__last_seen_at")
    status = StringColumn("Status")

    filter_name = FilterText("Name", field="name")
    filter_test = FilterText("Test", field="name")

    template_name = "web/_worker-list.html"
    default_column = "name"

    def init(self) -> None:
        super().init()
        # pool = self.columns["pool"]
        # pool.filters.add("_", NoPoolFilter())
        # for pk, name in (
        #     WorkerPool.objects.filter(worker__in=self.queryset)
        #     .distinct()
        #     .values_list("id", "name")
        # ):
        #     pool.filters.add(name, PoolFilter(pk))

        # status = self.columns["status"]
        # status.filters.add(
        #     "disabled",
        #     WorkerStatusFilter(Q(token__isnull=True) | Q(token__enabled=False)),
        # )
        # status.filters.add(
        #     "disconnected",
        #     WorkerStatusFilter(
        #         Q(token__enabled=True, connected_at__isnull=True)
        #     ),
        # )
        # status.filters.add(
        #     "running",
        #     WorkerStatusFilter(
        #         Q(
        #             token__enabled=True,
        #             connected_at__isnull=False,
        #             assigned_work_requests__status=(
        #                 WorkRequest.Statuses.RUNNING
        #             ),
        #         )
        #     ),
        # )
        # status.filters.add(
        #     "idle",
        #     WorkerStatusFilter(
        #         Q(token__enabled=True, connected_at__isnull=False)
        #         & ~Q(
        #             assigned_work_requests__status=(
        #                 WorkRequest.Statuses.RUNNING
        #             ),
        #         ),
        #     ),
        # )


class WorkerPoolTable(Table[WorkerPool]):
    """Table set up for WorkerPool."""

    name = StringColumn("Name", ordering="name")
    enabled = StringColumn("Enabled", ordering="enabled")
    instance_wide = StringColumn("Instance-wide", ordering="instance_wide")
    ephemeral = StringColumn("Ephemeral", ordering="ephemeral")
    workers = StringColumn("Workers", ordering="workers")

    template_name = "web/_worker_pool-list.html"
    default_column = "name"


class WorkRequestTable(Table[WorkRequest]):
    """Table set up for WorkRequest."""

    id_ = NumberColumn("ID", ordering="pk", name="id")
    created_at = DateTimeColumn("Created", ordering="created_at")
    task_type = StringColumn("Task type", ordering="task_type")
    task_name = StringColumn("Task", ordering="task_name")
    status = StringColumn("Status", ordering="status")
    result = StringColumn("Result", ordering="result")

    template_name = "web/_work_request-list.html"
    default_column = "-created_at"


class CollectionItemTable(Table[CollectionItem]):
    """Table set up for CollectionItem."""

    category = StringColumn("Category", ordering="category")
    name = StringColumn("Name", ordering="name")
    created_at = DateTimeColumn("Created at", ordering="created_at")
    details = Column("Details")

    template_name = "web/_collection_item-list.html"
    default_column = "category"
