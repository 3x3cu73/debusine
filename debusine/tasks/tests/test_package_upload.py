# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for uploading Debian packages to an upload queue."""

import logging
import os
import shutil
from pathlib import Path
from typing import Any
from unittest import mock

from debusine.artifacts import LocalArtifact
from debusine.artifacts.models import ArtifactCategory
from debusine.client.models import ArtifactResponse, RemoteArtifact
from debusine.tasks.models import PackageUploadDynamicData
from debusine.tasks.package_upload import PackageUpload
from debusine.tasks.tests.ftp_server import FakeFTPServerProcess
from debusine.tasks.tests.helper_mixin import (
    ExternalTaskHelperMixin,
    FakeTaskDatabase,
)
from debusine.tasks.tests.sftp_server import FakeSFTPServerProcess
from debusine.test import TestCase
from debusine.test.utils import create_artifact_response


class PackageUploadTests(ExternalTaskHelperMixin[PackageUpload], TestCase):
    """Tests for :py:class:`PackageUpload`."""

    SAMPLE_TASK_DATA = {
        "input": {"upload": "internal@collections/name:upload-source"},
        "target": "ftp://upload.example.org/queue/",
    }

    def setUp(self) -> None:
        """Initialize test."""
        self.configure_task()

        # Silence logging from pyftpdlib.
        pyftpdlib_logger = logging.getLogger("pyftpdlib")
        self.addCleanup(setattr, pyftpdlib_logger, "handlers", [])
        pyftpdlib_logger.addHandler(logging.NullHandler())

    def tearDown(self) -> None:
        """Delete debug log files directory if it exists."""
        if self.task._debug_log_files_directory:
            self.task._debug_log_files_directory.cleanup()

    def test_compute_dynamic_data(self) -> None:
        """Dynamic data receives relevant artifact IDs."""
        task_db = FakeTaskDatabase(
            single_lookups={
                # input.upload
                ("internal@collections/name:upload-source", None): 10
            }
        )

        self.assertEqual(
            self.task.compute_dynamic_data(task_db),
            PackageUploadDynamicData(input_upload_id=10),
        )

    def test_fetch_input_upload_wrong_category(self) -> None:
        """fetch_input checks the category of the input.upload artifact."""
        self.task.work_request_id = 1
        self.task.dynamic_data = PackageUploadDynamicData(input_upload_id=10)
        debusine_mock = self.mock_debusine()
        debusine_mock.download_artifact.return_value = create_artifact_response(
            id=10, category=ArtifactCategory.TEST
        )

        self.assertFalse(
            self.task.fetch_input(self.create_temporary_directory())
        )

        assert self.task._debug_log_files_directory is not None
        self.assertEqual(
            Path(
                self.task._debug_log_files_directory.name, "fetch_input.log"
            ).read_text(),
            "Expected input.upload of category debian:upload; got "
            "debusine:test\n",
        )

    def test_fetch_input_gathers_upload_paths(self) -> None:
        """fetch_input gathers information from the input.upload artifact."""
        debian_upload_artifact = self.fake_debian_upload_artifact()
        self.task.work_request_id = 1
        self.task.dynamic_data = PackageUploadDynamicData(
            input_upload_id=debian_upload_artifact.id
        )
        debusine_mock = self.mock_debusine()

        def download_artifact(
            artifact_id: int, destination: Path, *, tarball: bool = False
        ) -> ArtifactResponse:
            assert artifact_id == debian_upload_artifact.id
            assert not tarball
            for file_name in debian_upload_artifact.files:
                target = destination / file_name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(file_name)
            return debian_upload_artifact

        debusine_mock.download_artifact.side_effect = download_artifact
        destination = self.create_temporary_directory()

        self.assertTrue(self.task.fetch_input(destination))

        # The .changes file is sorted to the end of _upload_paths.
        assert self.task._upload_paths is not None
        self.assertCountEqual(
            self.task._upload_paths,
            [destination / name for name in debian_upload_artifact.files],
        )
        self.assertTrue(self.task._upload_paths[-1].name.endswith(".changes"))

    def test_run_ftp(self) -> None:
        """run() can make an upload using FTP."""
        username = "user"
        remote_home_directory = self.create_temporary_directory()
        (remote_home_directory / "queue").mkdir()
        server = FakeFTPServerProcess(username, remote_home_directory)
        server.start()
        self.addCleanup(server.stop)
        host, port = server.address
        self.configure_task(
            override={"target": f"ftp://{username}@{host}:{port}/queue/"}
        )
        directory = self.create_temporary_directory()
        deb_path = directory / "foo_1.0-1_amd64.deb"
        changes_path = directory / "foo_1.0-1_amd64.changes"
        self.write_deb_file(deb_path)
        self.write_changes_file(changes_path, [deb_path])
        self.task._upload_paths = [deb_path, changes_path]

        self.assertTrue(self.task.run(self.create_temporary_directory()))

        for path in (deb_path, changes_path):
            self.assertEqual(
                (remote_home_directory / "queue" / path.name).read_bytes(),
                path.read_bytes(),
            )

    def test_run_ftp_no_path(self) -> None:
        """run() handles FTP URLs with no path."""
        username = "user"
        remote_home_directory = self.create_temporary_directory()
        server = FakeFTPServerProcess(username, remote_home_directory)
        server.start()
        self.addCleanup(server.stop)
        host, port = server.address
        self.configure_task(
            override={"target": f"ftp://{username}@{host}:{port}"}
        )
        directory = self.create_temporary_directory()
        deb_path = directory / "foo_1.0-1_amd64.deb"
        changes_path = directory / "foo_1.0-1_amd64.changes"
        self.write_deb_file(deb_path)
        self.write_changes_file(changes_path, [deb_path])
        self.task._upload_paths = [deb_path, changes_path]

        self.assertTrue(self.task.run(self.create_temporary_directory()))

        for path in (deb_path, changes_path):
            self.assertEqual(
                (remote_home_directory / path.name).read_bytes(),
                path.read_bytes(),
            )

    def test_run_ftp_retries_timeouts(self) -> None:
        """run() retries FTP upload timeouts."""
        directory = self.create_temporary_directory()
        changes_path = directory / "foo_1.0-1_amd64.changes"
        self.write_changes_file(changes_path, [])
        self.task._upload_paths = [changes_path]

        with (
            mock.patch(
                "debusine.tasks.package_upload.FTP",
                side_effect=[TimeoutError(f"Boom {i}") for i in range(3)],
            ),
            self.assertRaisesRegex(TimeoutError, "Boom 2"),
        ):
            self.task.run(self.create_temporary_directory())

        assert self.task._debug_log_files_directory is not None
        self.assertEqual(
            Path(
                self.task._debug_log_files_directory.name, "package-upload.log"
            ).read_text(),
            "".join(
                [
                    f"Uploading to {self.task.data.target}\n",
                    "Upload failed: Boom 0\n",
                    "Upload failed: Boom 1\n",
                    "Upload failed: Boom 2\n",
                ]
            ),
        )

    def test_run_sftp(self) -> None:
        """run() can make an upload using SFTP."""
        self.configure_task(
            override={"target": "sftp://upload.example.org/queue/"}
        )
        queue_directory = self.create_temporary_directory()
        server = FakeSFTPServerProcess()
        home_directory = self.create_temporary_directory()
        (home_directory / ".ssh").mkdir()
        (id_ed25519 := home_directory / ".ssh" / "id_ed25519").write_text(
            server.user_key.private_openssh
        )
        (home_directory / ".ssh" / "config").write_text(
            f"IdentityFile {id_ed25519}\n"
        )
        server.start()
        self.addCleanup(server.stop)
        host, port = server.address
        self.configure_task(
            override={"target": f"sftp://user@{host}:{port}{queue_directory}"}
        )
        directory = self.create_temporary_directory()
        deb_path = directory / "foo_1.0-1_amd64.deb"
        changes_path = directory / "foo_1.0-1_amd64.changes"
        self.write_deb_file(deb_path)
        self.write_changes_file(changes_path, [deb_path])
        self.task._upload_paths = [deb_path, changes_path]

        with mock.patch.dict(os.environ, {"HOME": str(home_directory)}):
            self.assertTrue(self.task.run(self.create_temporary_directory()))

        for path in (deb_path, changes_path):
            self.assertEqual(
                (queue_directory / path.name).read_bytes(), path.read_bytes()
            )

    def test_run_sftp_retries_timeouts(self) -> None:
        """run() retries SFTP upload timeouts."""
        self.configure_task(
            override={"target": "sftp://upload.example.org/queue/"}
        )
        directory = self.create_temporary_directory()
        changes_path = directory / "foo_1.0-1_amd64.changes"
        self.write_changes_file(changes_path, [])
        self.task._upload_paths = [changes_path]

        with (
            mock.patch(
                "debusine.tasks.package_upload.Connection",
                side_effect=[TimeoutError(f"Boom {i}") for i in range(3)],
            ),
            self.assertRaisesRegex(TimeoutError, "Boom 2"),
        ):
            self.task.run(self.create_temporary_directory())

        assert self.task._debug_log_files_directory is not None
        self.assertEqual(
            Path(
                self.task._debug_log_files_directory.name, "package-upload.log"
            ).read_text(),
            "".join(
                [
                    f"Uploading to {self.task.data.target}\n",
                    "Upload failed: Boom 0\n",
                    "Upload failed: Boom 1\n",
                    "Upload failed: Boom 2\n",
                ]
            ),
        )

    def test_execute_end_to_end(self) -> None:
        """End-to-end execution works."""
        username = "user"
        remote_home_directory = self.create_temporary_directory()
        (remote_home_directory / "queue").mkdir()
        server = FakeFTPServerProcess(username, remote_home_directory)
        server.start()
        self.addCleanup(server.stop)
        host, port = server.address
        self.configure_task(
            override={"target": f"ftp://{username}@{host}:{port}/queue/"}
        )
        debian_upload_artifact = self.fake_debian_upload_artifact()
        self.task.work_request_id = 1
        self.task.dynamic_data = PackageUploadDynamicData(
            input_upload_id=debian_upload_artifact.id
        )
        directory = self.create_temporary_directory()
        non_changes_paths = [
            directory / name
            for name in debian_upload_artifact.files
            if not name.endswith(".changes")
        ]
        for path in non_changes_paths:
            path.write_text(path.name)
        [changes_path] = [
            directory / name
            for name in debian_upload_artifact.files
            if name.endswith(".changes")
        ]
        self.write_changes_file(changes_path, non_changes_paths)
        debug_logs_directory = self.create_temporary_directory()
        debusine_mock = self.mock_debusine()

        def download_artifact(
            artifact_id: int, destination: Path, *, tarball: bool = False
        ) -> ArtifactResponse:
            assert artifact_id == debian_upload_artifact.id
            assert not tarball
            for file_name in debian_upload_artifact.files:
                target = destination / file_name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(file_name)
            return debian_upload_artifact

        def upload_artifact(
            local_artifact: LocalArtifact[Any], **kwargs: Any
        ) -> RemoteArtifact:
            assert (
                local_artifact.category
                == ArtifactCategory.WORK_REQUEST_DEBUG_LOGS
            )
            for name, path in local_artifact.files.items():
                shutil.copy(path, debug_logs_directory / name)
            return RemoteArtifact(id=20, workspace="testing")

        debusine_mock.download_artifact.side_effect = download_artifact
        debusine_mock.upload_artifact.side_effect = upload_artifact

        self.assertTrue(self.task.execute())

        self.assertEqual(debusine_mock.upload_artifact.call_count, 1)
        self.assertCountEqual(
            debug_logs_directory.iterdir(),
            [debug_logs_directory / "package-upload.log"],
        )
        assert self.task._upload_paths is not None
        self.assertEqual(
            (debug_logs_directory / "package-upload.log").read_text(),
            "".join(
                [f"Uploading to {self.task.data.target}\n"]
                + [
                    f"Uploading {path.name}\n"
                    for path in self.task._upload_paths
                ]
                + ["Upload succeeded\n"]
            ),
        )

    def test_label(self) -> None:
        """Test get_label."""
        self.assertEqual(
            self.task.get_label(), "upload to ftp://upload.example.org/queue/"
        )
