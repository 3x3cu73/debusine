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
from debusine.web.views.table import Column, Ordering, Table


class GroupMembershipTable(Table[GroupMembership]):
    """Table set up for Group."""

    name = Column(
        "Name",
        ordering=Ordering(
            asc=["user__username", "role"], desc=["-user__username", "role"]
        ),
    )
    display_name = Column("Display name")
    role = Column(
        "Role",
        ordering=Ordering(
            asc=["role", "user__username"], desc=["-role", "user__username"]
        ),
    )

    template_name = "web/_group_membership-list.html"
    default_column = "role"


class GroupAuditLogTable(Table[GroupAuditLog]):
    """Table set up for GroupAuditLog."""

    date = Column("Date", ordering="created_at")
    actor = Column(
        "User",
        ordering=Ordering(
            asc=["actor__username", "-created_at"],
            desc=["-actor__username", "-created_at"],
        ),
    )
    message = Column("Message")

    template_name = "web/_group_audit_log-list.html"
    default_column = "-date"


class WorkerTable(Table[Worker]):
    """Table set up for Worker."""

    type_ = Column("Type", ordering="worker_type", name="type")
    name = Column("Name", ordering="name")
    pool = Column("Pool", ordering="worker_pool")
    last_seen = Column("Last seen", ordering="token__last_seen_at")
    status = Column("Status")

    template_name = "web/_worker-list.html"
    default_column = "name"


class WorkerPoolTable(Table[WorkerPool]):
    """Table set up for WorkerPool."""

    name = Column("Name", ordering="name")
    enabled = Column("Enabled", ordering="enabled")
    instance_wide = Column("Instance-wide", ordering="instance_wide")
    ephemeral = Column("Ephemeral", ordering="ephemeral")
    workers = Column("Workers", ordering="workers")

    template_name = "web/_worker_pool-list.html"
    default_column = "name"


class WorkRequestTable(Table[WorkRequest]):
    """Table set up for WorkRequest."""

    id_ = Column("ID", ordering="pk", name="id")
    created_at = Column("Created", ordering="created_at")
    task_type = Column("Task type", ordering="task_type")
    task_name = Column("Task", ordering="task_name")
    status = Column("Status", ordering="status")
    result = Column("Result", ordering="result")

    template_name = "web/_work_request-list.html"
    default_column = "-created_at"


class CollectionItemTable(Table[CollectionItem]):
    """Table set up for CollectionItem."""

    category = Column("Category", ordering="category")
    name = Column("Name", ordering="name")
    created_at = Column("Created at", ordering="created_at")

    template_name = "web/_collection_item-list.html"
    default_column = "category"
