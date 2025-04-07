# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Views related to workers."""

from typing import Any

from debusine.db.models import Worker
from debusine.tasks.models import WorkerType
from debusine.web.views.base import BaseUIView, ListViewBase
from debusine.web.views.pagination import Ordering, Pagination


class WorkersListView(BaseUIView, ListViewBase[Worker]):
    """List workers."""

    model = Worker
    template_name = "web/worker-list.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Add context to the default ListView data."""
        ctx = super().get_context_data(**kwargs)
        pagination = Pagination(
            self.request,
            self.get_queryset().select_related("worker_pool"),
            default_ordering=["name"],
            page_size=50,
        )
        pagination.add_column("type", "Type", Ordering("worker_type"))
        pagination.add_column("name", "Name", Ordering("name"))
        pagination.add_column("pool", "Pool", Ordering("worker_pool"))
        pagination.add_column(
            "last_seen", "Last seen", Ordering("token__last_seen_at")
        )
        ctx["pagination"] = pagination

        ctx["WorkerType"] = {wt.name: wt.value for wt in WorkerType}

        return ctx
