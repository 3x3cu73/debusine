# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""URLs for downloading artifacts."""

from django.urls import path

import debusine.web.views.artifacts as views

app_name = "artifacts"

urlpatterns = [
    path(
        "<int:artifact_id>/download/<path:path>",
        views.DownloadPathView.as_view(),
        name="download-path",
    ),
    path(
        "<int:artifact_id>/download/",
        views.DownloadPathView.as_view(),
        name="download",
    ),
    path(
        "<int:artifact_id>/raw/<int:file_in_artifact_id>/<path:path>",
        views.ArtifactDetailFileViewRaw.as_view(),
        name="detail-file-raw",
    ),
    path(
        "<int:artifact_id>/file/<int:file_in_artifact_id>/<path:path>",
        views.ArtifactDetailFileView.as_view(),
        name="detail-file",
    ),
    path(
        "<int:artifact_id>/",
        views.ArtifactDetailView.as_view(),
        name="detail",
    ),
    path(
        "build-log/<int:artifact_id>/",
        views.BuildLogView.as_view(),
        name="build-log",
    ),
    path("create/", views.CreateArtifactView.as_view(), name="create"),
]
