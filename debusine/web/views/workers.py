# Copyright 2024 The Debusine Developers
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

# TODO: replace with WorkspaceView in #582
from debusine.web.views.base import BaseUIView, ListViewBase
from debusine.web.views.utils import PaginationMixin


class WorkersListView(BaseUIView, PaginationMixin, ListViewBase[Worker]):
    """List workers."""

    model = Worker
    template_name = "web/worker-list.html"
    context_object_name = "worker_list"
    ordering = "name"
    paginate_by = 50

    # TODO: remove in #582, handled then by WorkspaceView
    def init_view(self) -> None:
        """Set the current workspace."""
        super().init_view()
        from debusine.db.models.workspaces import default_workspace

        self.set_current_workspace(default_workspace())

    def get_ordering(self) -> str:
        """Return field used for sorting."""
        order = self.request.GET.get("order")
        if order in (
            "name",
            "worker_type",
            "registered_at",
            "last_seen_at",
            "token__enabled",
        ):
            if self.request.GET["asc"] == "0":
                return "-" + order
            else:
                return order

        return "name"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Add context to the default ListView data."""
        context = super().get_context_data(**kwargs)

        context["order"] = self.get_ordering().removeprefix("-")

        context["asc"] = self.request.GET.get("asc", "0")

        context["WorkerType"] = {wt.name: wt.value for wt in WorkerType}

        return context
