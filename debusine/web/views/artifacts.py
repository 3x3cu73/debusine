# Copyright 2022-2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine artifact views."""

from enum import StrEnum
from functools import cached_property
from pathlib import PurePath
from typing import Any, assert_never

from django.db.models import QuerySet
from django.db.models.functions import Lower
from django.http import (
    Http404,
    HttpRequest,
    StreamingHttpResponse,
)
from django.http.response import HttpResponseBase
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.http import http_date
from django.views.generic import View

from rest_framework import status

import yaml

from debusine.artifacts.models import ArtifactCategory
from debusine.db.models import (
    Artifact,
    File,
    FileInArtifact,
)
from debusine.server.tar import TarArtifact
from debusine.server.views import (
    ArtifactInPublicWorkspace,
    IsTokenAuthenticated,
    IsUserAuthenticated,
    ValidatePermissionsMixin,
)
from debusine.web.forms import ArtifactForm
from debusine.web.utils import ui_prototype
from debusine.web.views.base import (
    CreateViewBase,
    DetailViewBase,
    ListViewBase,
)
from debusine.web.views.files import (
    FileDownloadMixin,
    FileUI,
    FileView,
    PathMixin,
)
from debusine.web.views.http_errors import HttpError400, catch_http_errors
from debusine.web.views.mixins import PaginationMixin
from debusine.web.views.ui_shortcuts import UIShortcut, UIShortcutsView


class ArtifactDetailView(
    UIShortcutsView,
    ValidatePermissionsMixin,
    PaginationMixin,
    ListViewBase[FileInArtifact],
):
    """Display an artifact and its files."""

    model = FileInArtifact
    template_name = "web/fileinartifact-list.html"
    ordering = "path"
    paginate_by = 50
    permission_denied_message = (
        "Non-public artifact: you might need to login "
        "or make a request with a valid Token header"
    )

    permission_classes = [
        IsUserAuthenticated | IsTokenAuthenticated | ArtifactInPublicWorkspace
    ]

    @cached_property
    def artifact(self) -> Artifact:
        """Return the artifact for this view."""
        artifact_id = self.kwargs["artifact_id"]
        try:
            return Artifact.objects.select_related(
                "created_by_work_request"
            ).get(pk=artifact_id)
        except Artifact.DoesNotExist:
            raise Http404(f"Artifact {artifact_id} does not exist")

    def get_queryset(self) -> QuerySet[FileInArtifact]:
        """Return the QuerySet for the current view."""
        return (
            self.model.objects.filter(artifact=self.artifact)
            .select_related("file")
            .order_by(Lower("path"))
        )

    @staticmethod
    def _get_file_list_context(
        fileinartifact: FileInArtifact,
    ) -> dict[str, Any]:
        """Get context data for a :class:`FileInArtifact`."""
        return {
            "file": fileinartifact,
            "path": fileinartifact.path,
            "name": PurePath(fileinartifact.path).name,
            "size": fileinartifact.file.size,
            "hash": fileinartifact.file.hash_digest.hex(),
        }

    def get_main_ui_shortcuts(self) -> list[UIShortcut]:
        """Return a list of UI shortcuts for this view."""
        shortcuts = super().get_main_ui_shortcuts()

        if self.artifact.category == ArtifactCategory.PACKAGE_BUILD_LOG:
            build_log = self.artifact
        else:
            build_log = None

        # TODO: I am not sure yet how to architecture category-dependenty
        # behaviour, and I'll postpone doing it until we have more cases that
        # should make it more obvious which way to refactor the code to avoid
        # a scattering of UI-related category matches
        if work_request := self.artifact.created_by_work_request:
            shortcuts.append(UIShortcut.create_work_request_view(work_request))
            if build_log is None:
                try:
                    build_log = Artifact.objects.get(
                        created_by_work_request=work_request,
                        category=ArtifactCategory.PACKAGE_BUILD_LOG,
                    )
                except Artifact.DoesNotExist:
                    pass

        if build_log:
            shortcuts.append(UIShortcut.create_build_log_view(build_log))

        shortcuts.append(UIShortcut.create_artifact_download(self.artifact))

        return shortcuts

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Return context for this view."""
        context = super().get_context_data(**kwargs)
        context["title"] = (
            f"Artifact {self.artifact.id} ({self.artifact.get_label()})"
        )

        file_list: list[dict[str, Any]] = []
        for file_in_artifact in self.object_list:
            file_list.append(self._get_file_list_context(file_in_artifact))
            self.add_object_shortcuts(
                file_in_artifact,
                UIShortcut.create_file_view(file_in_artifact),
                UIShortcut.create_file_view_raw(file_in_artifact),
                UIShortcut.create_file_download(file_in_artifact),
            )
            # TODO: UI shortcuts
        context["file_list"] = file_list
        context["artifact"] = self.artifact
        context["hash_algorithm"] = File.current_hash_algorithm
        context["data_yaml"] = yaml.safe_dump(self.artifact.data)
        context["download_artifact_tar_gz_url"] = (
            reverse(
                "artifacts:download",
                kwargs={"artifact_id": self.artifact.id},
            )
            + "?archive=tar.gz"
        )

        return context


class ArtifactDetailFileView(
    ValidatePermissionsMixin,
    UIShortcutsView,
    FileView,
    DetailViewBase[FileInArtifact],
):
    """Display a file from an artifact."""

    model = FileInArtifact
    template_name = "web/fileinartifact-detail.html"
    permission_denied_message = (
        "Non-public artifact: you might need to login "
        "or make a request with a valid Token header"
    )
    pk_url_kwarg = "file_in_artifact_id"

    permission_classes = [
        IsUserAuthenticated | IsTokenAuthenticated | ArtifactInPublicWorkspace
    ]

    def get_queryset(self) -> QuerySet[FileInArtifact]:
        """Get the queryset."""
        return (
            super()
            .get_queryset()
            .filter(
                artifact_id=self.kwargs["artifact_id"], path=self.kwargs["path"]
            )
        )

    def get_file_in_artifact(self) -> FileInArtifact:
        """Return the file to display."""
        return self.object

    def get_main_ui_shortcuts(self) -> list[UIShortcut]:
        """Return a list of UI shortcuts for this view."""
        shortcuts = super().get_main_ui_shortcuts()
        shortcuts.append(UIShortcut.create_file_view_raw(self.object))
        shortcuts.append(UIShortcut.create_file_download(self.object))
        shortcuts.append(UIShortcut.create_artifact_view(self.object.artifact))
        return shortcuts


class ArtifactDetailFileViewRaw(
    ValidatePermissionsMixin,
    PathMixin,
    FileDownloadMixin,
    View,
):
    """Download a file from an artifact, displayed inline."""

    permission_denied_message = (
        "Non-public artifact: you might need to login "
        "or make a request with a valid Token header"
    )
    permission_classes = [
        IsUserAuthenticated | IsTokenAuthenticated | ArtifactInPublicWorkspace
    ]

    def get(
        self, request: HttpRequest, **kwargs: Any  # noqa: U100
    ) -> HttpResponseBase:
        """Download file with disposition inline."""
        file_in_artifact = get_object_or_404(
            FileInArtifact,
            artifact_id=self.kwargs["artifact_id"],
            id=self.kwargs["file_in_artifact_id"],
            path=self.path.rstrip("/"),
        )
        ui_info = FileUI.from_file_in_artifact(file_in_artifact)
        return self.stream_file(file_in_artifact, ui_info, download=False)


class DownloadFormat(StrEnum):
    """Available download formats."""

    AUTO = "auto"
    TAR_GZ = "tar.gz"


class DownloadPathView(
    ValidatePermissionsMixin, PathMixin, FileDownloadMixin, View
):
    """View to download an artifact (in .tar.gz or list its files)."""

    permission_denied_message = (
        "Non-public artifact: you might need to login "
        "or make a request with a valid Token header"
    )
    permission_classes = [
        IsUserAuthenticated | IsTokenAuthenticated | ArtifactInPublicWorkspace
    ]

    @cached_property
    def artifact(self) -> Artifact:
        """Return the artifact for this view."""
        artifact_id = self.kwargs["artifact_id"]
        try:
            return Artifact.objects.get(pk=artifact_id)
        except Artifact.DoesNotExist:
            raise Http404(f"Artifact {artifact_id} does not exist")

    @cached_property
    def download_format(self) -> DownloadFormat:
        """Return the download format."""
        if (archive := self.request.GET.get("archive", None)) is None:
            return DownloadFormat.AUTO
        try:
            return DownloadFormat(archive)
        except ValueError:
            values = ", ".join(e.value for e in DownloadFormat)
            raise HttpError400(
                f"Invalid archive parameter: {archive!r}. Supported: {values}"
            )

    @catch_http_errors
    def get(self, request: HttpRequest, **kwargs: Any) -> HttpResponseBase:
        """Download files from the artifact in .tar.gz."""
        if not self.path:
            # Download the whole artifact
            return self._get_artifact()

        try:
            # Try to return a file
            file_in_artifact = self.artifact.fileinartifact_set.get(
                path=self.path.rstrip("/")
            )
            return self._get_file(file_in_artifact)
        except FileInArtifact.DoesNotExist:
            # No file exist
            pass

        # Try to return a .tar.gz / list of files for the directory
        directory_exists = self.artifact.fileinartifact_set.filter(
            path__startswith=self.path
        ).exists()
        if directory_exists:
            return self._get_directory()

        # Neither a file nor directory existed, HTTP 404
        context = {
            "error": f'Artifact {self.artifact.id} does not have any file '
            f'or directory for "{self.kwargs["path"]}"'
        }
        return TemplateResponse(
            request, "404.html", context, status=status.HTTP_404_NOT_FOUND
        )

    def _get_artifact(self) -> HttpResponseBase:
        match self.download_format:
            case DownloadFormat.AUTO:
                if self.artifact.fileinartifact_set.count() == 1:
                    file_in_artifact = self.artifact.fileinartifact_set.first()
                    assert file_in_artifact is not None
                    return self._get_file(file_in_artifact)
                else:
                    return self._get_directory_tar_gz()
            case DownloadFormat.TAR_GZ:
                return self._get_directory_tar_gz()
            case _ as unreachable:
                assert_never(unreachable)

    def _get_directory(self) -> HttpResponseBase:
        match self.download_format:
            case DownloadFormat.TAR_GZ:
                return self._get_directory_tar_gz()
            case _:
                raise HttpError400(
                    "archive argument needed when downloading directories"
                )

    def _get_directory_tar_gz(self) -> HttpResponseBase:
        # Currently due to https://code.djangoproject.com/ticket/33735
        # the .tar.gz file is kept in memory by Django (asgi) and the
        # first byte to be sent to the client happens when the .tar.gz has
        # been all generated. When the Django ticket is fixed the .tar.gz
        # will be served as soon as a file is added and the memory usage will
        # be reduced to TarArtifact._chunk_size_mb

        response = StreamingHttpResponse(
            TarArtifact(
                self.artifact,
                None if self.path == "" else self.path,
            ),
            status=status.HTTP_200_OK,
        )
        response["Content-Type"] = "application/octet-stream"

        directory_name = ""
        if self.path != "":
            directory_name = self.path.removesuffix("/")
            directory_name = directory_name.replace("/", "_")
            directory_name = f"-{directory_name}"

        filename = f"artifact-{self.artifact.id}{directory_name}.tar.gz"
        disposition = f'attachment; filename="{filename}"'
        response["Content-Disposition"] = disposition
        response["Last-Modified"] = http_date(
            self.artifact.created_at.timestamp()
        )

        return response

    def _get_file(self, file_in_artifact: FileInArtifact) -> HttpResponseBase:
        """Return a response that streams the_given file."""
        ui_info = FileUI.from_file_in_artifact(file_in_artifact)
        return self.stream_file(file_in_artifact, ui_info, download=True)


class CreateArtifactView(
    ValidatePermissionsMixin, CreateViewBase[Artifact, ArtifactForm]
):
    """View to create an artifact (uploading files)."""

    template_name = "web/artifact-create.html"
    form_class = ArtifactForm

    permission_denied_message = (
        "You need to be authenticated to create an Artifact"
    )
    permission_classes = [IsUserAuthenticated]

    def get_form_kwargs(self) -> dict[str, Any]:
        """Extend the default kwarg arguments: add "user"."""
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_success_url(self):
        """Redirect to the view to see the created artifact."""
        return reverse(
            "artifacts:detail",
            kwargs={"artifact_id": self.object.id},
        )


@ui_prototype
class BuildLogView(
    ValidatePermissionsMixin,
    FileView,
    UIShortcutsView,
    DetailViewBase[Artifact],
):
    """Nice display of a build log."""

    model = Artifact
    pk_url_kwarg = "artifact_id"
    context_object_name = "buildlog"
    template_name = "web/build-log-detail.html"
    permission_denied_message = (
        "Non-public artifact: you might need to login "
        "or make a request with a valid Token header"
    )

    permission_classes = [
        IsUserAuthenticated | IsTokenAuthenticated | ArtifactInPublicWorkspace
    ]

    def get_main_ui_shortcuts(self) -> list[UIShortcut]:
        """Return a list of UI shortcuts for this view."""
        shortcuts = super().get_main_ui_shortcuts()
        if work_request := self.object.created_by_work_request:
            shortcuts.append(UIShortcut.create_work_request_view(work_request))
        shortcuts.append(UIShortcut.create_file_view_raw(self.file_in_artifact))
        shortcuts.append(UIShortcut.create_file_download(self.file_in_artifact))
        shortcuts.append(UIShortcut.create_artifact_view_raw(self.object))
        return shortcuts

    def get_file_in_artifact(self) -> FileInArtifact:
        """Get the file_in_artifact to display."""
        file_in_artifact = FileInArtifact.objects.filter(
            artifact=self.object
        ).first()
        if file_in_artifact is None:
            raise Http404(f"Artifact {self.object.id} does not contain files")
        return file_in_artifact
