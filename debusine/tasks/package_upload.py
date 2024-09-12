# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Task to upload Debian packages to an upload queue."""

from datetime import timedelta
from ftplib import FTP
from pathlib import Path
from typing import Any

from fabric import Connection

import tenacity

from debusine.artifacts.models import ArtifactCategory
from debusine.tasks import BaseExternalTask
from debusine.tasks.models import PackageUploadData, PackageUploadDynamicData
from debusine.tasks.server import TaskDatabaseInterface


# At some point it might be useful to make this configurable, but hardcoding
# it will do for now.
_TIMEOUT = timedelta(seconds=15)


class PackageUpload(
    BaseExternalTask[PackageUploadData, PackageUploadDynamicData]
):
    """Task that uploads Debian packages to an upload queue."""

    TASK_VERSION = 1

    def __init__(
        self,
        task_data: dict[str, Any],
        dynamic_task_data: dict[str, Any] | None = None,
    ) -> None:
        """Initialize object."""
        super().__init__(task_data, dynamic_task_data)

        self._upload_paths: list[Path] | None = None

    def compute_dynamic_data(
        self, task_database: TaskDatabaseInterface
    ) -> PackageUploadDynamicData:
        """Resolve artifact lookups for this task."""
        return PackageUploadDynamicData(
            input_upload_id=task_database.lookup_single_artifact(
                self.data.input.upload
            )
        )

    def fetch_input(self, destination: Path) -> bool:
        """Download the required artifacts."""
        assert self.dynamic_data

        upload = self.fetch_artifact(
            self.dynamic_data.input_upload_id, destination
        )
        if upload.category != ArtifactCategory.UPLOAD:
            self.append_to_log_file(
                "fetch_input.log",
                [
                    f"Expected input.upload of category "
                    f"{ArtifactCategory.UPLOAD}; got {upload.category}"
                ],
            )
            return False

        self._upload_paths = sorted(
            [destination / name for name in upload.files],
            # Some upload queues use the appearance of the .changes file as
            # an indication that the upload is complete, so sort it to the
            # end.
            key=lambda path: path.name.endswith(".changes"),
        )

        return True

    @tenacity.retry(
        stop=tenacity.stop_after_attempt(3),
        retry=(
            tenacity.retry_if_exception_type(OSError)
            | tenacity.retry_if_exception_type(TimeoutError)
        ),
        reraise=True,
    )
    def _upload_ftp(self) -> None:
        """Make an upload using FTP."""
        assert self._upload_paths is not None

        target = self.data.target
        assert target.host is not None

        try:
            with FTP(timeout=_TIMEOUT.total_seconds()) as ftp:
                ftp.connect(host=target.host, port=int(target.port or 0))
                ftp.login(user=target.user or "", passwd=target.password or "")
                if target.path:
                    ftp.cwd(target.path)
                for path in self._upload_paths:
                    self.append_to_log_file(
                        "package-upload.log", [f"Uploading {path.name}"]
                    )
                    with path.open(mode="rb") as f:
                        ftp.storbinary(f"STOR {path.name}", f)
        except Exception as e:
            self.append_to_log_file(
                "package-upload.log", [f"Upload failed: {e}"]
            )
            raise

    @tenacity.retry(
        stop=tenacity.stop_after_attempt(3),
        retry=(
            tenacity.retry_if_exception_type(OSError)
            | tenacity.retry_if_exception_type(TimeoutError)
        ),
        reraise=True,
    )
    def _upload_sftp(self) -> None:
        """Make an upload using SFTP."""
        assert self._upload_paths is not None

        target = self.data.target
        assert target.host is not None

        try:
            with Connection(
                host=target.host,
                user=target.user,
                port=None if target.port is None else int(target.port),
                connect_timeout=_TIMEOUT.total_seconds(),
            ) as connection:
                for path in self._upload_paths:
                    self.append_to_log_file(
                        "package-upload.log", [f"Uploading {path.name}"]
                    )
                    connection.put(
                        path, str(Path(target.path or "", path.name))
                    )
        except Exception as e:
            self.append_to_log_file(
                "package-upload.log", [f"Upload failed: {e}"]
            )
            raise

    def run(self, execute_directory: Path) -> bool:  # noqa: U100
        """Execute the task."""
        self.append_to_log_file(
            "package-upload.log", [f"Uploading to {self.data.target}"]
        )
        match self.data.target.scheme:
            case "ftp":
                self._upload_ftp()
            case "sftp":
                self._upload_sftp()
            case _ as unreachable:
                raise AssertionError(f"Unexpected URL scheme: {unreachable}")
        self.append_to_log_file("package-upload.log", ["Upload succeeded"])
        return True

    def get_label(self) -> str:
        """Return the task label."""
        return f"upload to {self.data.target}"
