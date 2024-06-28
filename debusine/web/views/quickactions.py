# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""
View extension to add context-dependent quick action widgets.

A quick action is a widget that can be rendered associated to a UI element to
provide a shortcut to commonly used actions related to it.
"""

from typing import NamedTuple, Self

from django.db.models import Model
from django.template.backends.utils import csrf_input
from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import SafeString
from django.views.generic.base import ContextMixin

from debusine.artifacts.models import ArtifactCategory
from debusine.db.models import Artifact, WorkRequest


class QuickAction(NamedTuple):
    """Renderable UI shortcut."""

    #: User-readable label
    label: str
    #: Icon (name in the Bootstrap icon set, without the leading "bi-")
    icon: str
    #: Target URL for the action
    url: str

    def render(self, context) -> SafeString:  # noqa: U100
        """Render the quick action as an <a> button."""
        return format_html(
            "<a class='btn btn-outline-secondary'"
            " href='{url}' title='{label}'>"
            "<span class='bi bi-{icon}'></span>"
            "</a>",
            label=self.label,
            icon=self.icon,
            url=self.url,
        )

    @classmethod
    def create_work_request_view(cls, work_request: WorkRequest) -> Self:
        """Create a quick action to view a work request."""
        return cls(
            label="View work request",
            icon="hammer",
            url=reverse("work_requests:detail", kwargs={"pk": work_request.pk}),
        )

    @classmethod
    def create_work_request_retry(
        cls, work_request: WorkRequest
    ) -> "QuickAction":
        """Create a quick action to retry a work request."""
        return QuickActionPOST(
            label="Retry work request",
            icon="arrow-repeat",
            url=reverse("work_requests:retry", kwargs={"pk": work_request.pk}),
        )

    @classmethod
    def create_artifact_view(cls, artifact: Artifact) -> Self:
        """Create a quick action to view an artifact."""
        match artifact.category:
            case ArtifactCategory.PACKAGE_BUILD_LOG:
                return cls.create_build_log_view(artifact)
            case _:
                return cls.create_artifact_view_raw(artifact)

    @classmethod
    def create_artifact_view_raw(cls, artifact: Artifact) -> Self:
        """Create a quick action to view an artifact."""
        return cls(
            label="View artifact",
            icon="zoom-in",
            url=reverse(
                "artifacts:detail", kwargs={"artifact_id": artifact.pk}
            ),
        )

    @classmethod
    def create_build_log_view(cls, artifact: Artifact) -> Self:
        """Create a quick action to view a build log."""
        return cls(
            label="View build log",
            icon="journal-text",
            url=reverse(
                "artifacts:build-log", kwargs={"artifact_id": artifact.pk}
            ),
        )

    @classmethod
    def create_artifact_download(cls, artifact: Artifact) -> Self:
        """Create a quick action to download an artifact."""
        return cls(
            label="Download artifact",
            icon="file-earmark-arrow-down",
            url=reverse(
                "artifacts:download", kwargs={"artifact_id": artifact.pk}
            )
            + "?archive=tar.gz",
        )


class QuickActionPOST(QuickAction):
    """Quick action that triggers a POST."""

    def render(self, context) -> SafeString:
        """Render the quick action as a form."""
        return format_html(
            "<form method='post' action='{url}'>{csrf}"
            "<button type='submit' class='btn btn-primary bi bi-{icon}'"
            " title='{label}'></button>"
            "</form>",
            csrf=csrf_input(context["request"]),
            label=self.label,
            icon=self.icon,
            url=self.url,
        )


class QuickActionsView(ContextMixin):
    """View mixin to contribute quick actions to template contexts."""

    def get_main_quick_actions(self) -> list[QuickAction]:
        """Return a list of quick actions for this view."""
        return []

    def add_object_actions(self, obj: Model, *actions: QuickAction) -> None:
        """
        Store a quick action for an object.

        This allows computing object-specific shortcuts when it's possible to
        do it in a database-efficient way, and stores them to be looked up in a
        way that is convenient for the templates.
        """
        stored = getattr(obj, "_quick_actions", None)
        if stored is None:
            stored = []
            setattr(obj, "_quick_actions", stored)
        stored.extend(actions)

    def get_context_data(self, **kwargs):
        """Add main quick actions to the template context."""
        context = super().get_context_data(**kwargs)
        context["main_quick_actions"] = self.get_main_quick_actions()
        return context
