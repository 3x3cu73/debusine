# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the blhc task support on the worker."""
import itertools
from pathlib import Path
from typing import Any
from unittest import TestCase, mock
from unittest.mock import call

from debusine.artifacts import BlhcArtifact
from debusine.client.models import (
    RemoteArtifact,
)
from debusine.tasks import TaskConfigError
from debusine.tasks.blhc import Blhc, BlhcFlags, BlhcVersionParseError
from debusine.tasks.enums import WorkerType
from debusine.tasks.tests.helper_mixin import ExternalTaskHelperMixin
from debusine.test import TestHelpersMixin


class BlhcDataTests(TestCase):
    """Tests for Blhc task data."""

    def test_enums_str(self):
        """Test enum stringification."""
        for enum_cls in (BlhcFlags,):
            with self.subTest(enum_cls=enum_cls):
                for el in enum_cls:
                    with self.subTest(el=el):
                        self.assertEqual(str(el), el.value)


class BlhcTaskTests(TestHelpersMixin, ExternalTaskHelperMixin[Blhc], TestCase):
    """Test the Blhc Task class."""

    SAMPLE_TASK_DATA = {
        "input": {"artifact_id": 421},
    }

    def setUp(self):  # noqa: D102
        self.task = Blhc(self.SAMPLE_TASK_DATA)

        # Different tests might try to get the blhc version when
        # preparing the summary. It's not relevant and the CI system
        # might not have "blhc" installed
        self._get_blhc_version_patcher = self.patch_get_blhc_version("0.12")

    def tearDown(self):
        """Delete directory to avoid ResourceWarning with python -m unittest."""
        if self.task._debug_log_files_directory is not None:
            self.task._debug_log_files_directory.cleanup()

    def patch_get_blhc_version(self, version: str) -> Any:
        """
        Patch Blhc._get_blhc_version().

        :param version: version returned by the mock
        :return: the patcher
        """
        patcher = mock.patch.object(Blhc, "_get_blhc_version")
        mocked = patcher.start()
        mocked.return_value = version
        self.addCleanup(patcher.stop)

        return patcher

    def test_get_blhc_version(self):
        """_get_blhc_version() returns the correct blhc version."""
        self._get_blhc_version_patcher.stop()
        patcher = mock.patch("debusine.tasks.blhc.subprocess.check_output")
        mocked = patcher.start()
        version = "0.12"
        mocked.return_value = f"blhc {version}  Copyright (C)"
        self.addCleanup(patcher.stop)
        self.assertEqual(self.task._get_blhc_version(), version)

    def test_get_blhc_version_odd_output(self):
        """_get_blhc_version() raises an exception on a parsing error."""
        self._get_blhc_version_patcher.stop()
        patcher = mock.patch("debusine.tasks.blhc.subprocess.check_output")
        mocked = patcher.start()
        mocked.return_value = "nonsense"
        self.addCleanup(patcher.stop)

        self.assertRaisesRegex(
            BlhcVersionParseError,
            r"^nonsense$",
            self.task._get_blhc_version,
        )

    def test_blhc_version(self):
        """_blhc_version is a cached property."""
        self._get_blhc_version_patcher.stop()
        patcher = mock.patch("debusine.tasks.blhc.subprocess.check_output")
        mocked = patcher.start()
        version = "0.12"
        mocked.return_value = f"blhc {version}  Copyright (C)"
        self.addCleanup(patcher.stop)

        self.assertEqual(mocked.call_count, 0)
        self.assertEqual(self.task._blhc_version, version)
        self.assertEqual(mocked.call_count, 1)
        self.assertEqual(self.task._blhc_version, version)
        self.assertEqual(mocked.call_count, 1)

    def test_configure_fails_with_missing_required_data(self):  # noqa: D102
        with self.assertRaises(TaskConfigError):
            self.configure_task(override={"input": {}})

    def test_configure_with_blhc_version(self):
        """Configuration included "blhc_version". Saved, no exceptions."""
        version = "0.12"
        self.configure_task(override={"min_blhc_version": version})
        self.assertEqual(self.task.data.min_blhc_version, version)

    def test_configure_with_extra_flag(self):
        """Configuration included "extra_flags". Saved, no exceptions."""
        extra_flags = ["--bindnow"]

        directory = self.create_temporary_directory()
        (directory / "file.build").write_text("")

        self.configure_task(override={"extra_flags": extra_flags})
        self.assertEqual(self.task.data.extra_flags, extra_flags)

        self.assertTrue(self.task.configure_for_execution(directory))

    def test_configure_with_invalid_flag(self):
        """Configuration included "extra_flags". Saved, no exceptions."""
        extra_flags = ["--unknown-flag"]

        directory = self.create_temporary_directory()
        (directory / "file.build").write_text("")

        with self.assertRaises(TaskConfigError):
            self.configure_task(override={"extra_flags": extra_flags})

    def test_analyze_worker(self):
        """Test the analyze_worker() method."""
        self.mock_is_command_available({"blhc": True})
        metadata = self.task.analyze_worker()
        self.assertEqual(metadata["blhc:available"], True)

    def test_analyze_worker_blhc_not_available(self):
        """analyze_worker() handles blhc not being available."""
        self.mock_is_command_available({"blhc": False})
        metadata = self.task.analyze_worker()
        self.assertEqual(metadata["blhc:available"], False)

    def test_can_run_on(self):
        """can_run_on returns True if blhc is available."""
        self.assertTrue(
            self.task.can_run_on(
                {
                    "system:worker_type": WorkerType.EXTERNAL,
                    "blhc:available": True,
                    "blhc:version": self.task.TASK_VERSION,
                }
            )
        )

    def test_can_run_on_mismatched_task_version(self):
        """can_run_on returns False for mismatched task versions."""
        self.assertFalse(
            self.task.can_run_on(
                {
                    "system:worker_type": WorkerType.EXTERNAL,
                    "blhc:available": True,
                    "blhc:version": self.task.TASK_VERSION + 1,
                }
            )
        )

    def test_can_run_on_missing_tool(self):
        """can_run_on returns False if blhc is not available."""
        self.assertFalse(
            self.task.can_run_on(
                {
                    "system:worker_type": WorkerType.EXTERNAL,
                    "blhc:available": False,
                    "blhc:version": self.task.TASK_VERSION,
                }
            )
        )

    def test_can_run_on_valid_blhc_version(self):
        """Blhc.can_run_on() return False: invalid version."""
        directory = self.create_temporary_directory()
        self.create_temporary_file(suffix=".build", directory=directory)

        worker_version = "0.0.2"
        min_blhc_version = "0.0.1"

        self.patch_get_blhc_version(worker_version)

        self.configure_task(override={"min_blhc_version": min_blhc_version})
        self.assertEqual(self.task.data.min_blhc_version, min_blhc_version)

        self.assertTrue(
            self.task.can_run_on(
                {
                    "system:worker_type": WorkerType.EXTERNAL,
                    "blhc:available": True,
                    "blhc:blhc-version": worker_version,
                    "blhc:version": self.task.TASK_VERSION,
                }
            )
        )

    def test_can_run_on_invalid_blhc_version(self):
        """Blhc.can_run_on() return False: invalid version."""
        directory = self.create_temporary_directory()
        self.create_temporary_file(suffix=".build", directory=directory)

        worker_version = "0.0.1"
        min_blhc_version = "0.0.2"

        self.patch_get_blhc_version(worker_version)

        self.configure_task(override={"min_blhc_version": min_blhc_version})
        self.assertEqual(self.task.data.min_blhc_version, min_blhc_version)

        log_message = (
            f"blhc is installed at version {worker_version}, "
            f"but task requests version {min_blhc_version}"
        )

        with self.assertLogsContains(log_message, logger="debusine.tasks"):
            self.assertFalse(
                self.task.can_run_on(
                    {
                        "system:worker_type": WorkerType.EXTERNAL,
                        "blhc:available": True,
                        "blhc:blhc-version": worker_version,
                        "blhc:version": self.task.TASK_VERSION,
                    }
                )
            )

    def test_configure_for_execution_valid_blhc_version(self):
        """Blhc.configure_for_execution() return True: valid version."""
        directory = self.create_temporary_directory()
        (directory / "file.build").write_text("")

        min_version = "0.0.1"
        self.patch_get_blhc_version(min_version)

        self.configure_task(override={"min_blhc_version": min_version})
        self.assertTrue(self.task.configure_for_execution(directory))

    def test_configure_additional_properties_in_input(self):
        """Assert no additional properties in task_data input."""
        error_msg = "extra fields not permitted"
        with self.assertRaisesRegex(TaskConfigError, error_msg):
            self.configure_task(
                task_data={
                    "input": {
                        "artifact_id": 5,
                        "some_additional_property": 87,
                    }
                }
            )

    def test_configure_for_execution_from_artifact_id_error_no_build_logs(self):
        """configure_for_execution() no .build files: return False."""
        download_directory = self.create_temporary_directory()
        (file1 := download_directory / "file1.dsc").write_text("")
        (file2 := download_directory / "file2.changes").write_text("")

        self.patch_get_blhc_version("0.12")
        self.assertFalse(self.task.configure_for_execution(download_directory))

        files = sorted([str(file1), str(file2)])
        log_file_contents = (
            Path(self.task._debug_log_files_directory.name)
            / "configure_for_execution.log"
        ).read_text()
        self.assertEqual(
            log_file_contents,
            f"No *.build files to be analyzed. Files: {files}\n",
        )

    def test_cmdline_with_extra_flags(self):
        """Cmdline add extra_flags."""
        extra_flags = ["--bindnow"]
        self.configure_task(override={"extra_flags": extra_flags})
        self.task._blhc_target = [self.create_temporary_file()]

        cmdline = self.task._cmdline()

        self.assertIn(extra_flags[0], cmdline)
        self.assertEqual(cmdline[-1], str(self.task._blhc_target))

    def test_run_cmd_succeeded(self):
        """run_cmd_succeeded returns True if there's a regular exit status."""
        self.assertTrue(self.task.run_cmd_succeeded(0))
        self.assertTrue(self.task.run_cmd_succeeded(1))
        self.assertFalse(self.task.run_cmd_succeeded(None))

    def test_task_succeeded_empty_file_return_true(self):
        """task_succeeded() for an empty file return True."""
        directory = self.create_temporary_directory()
        (directory / Blhc.CAPTURE_OUTPUT_FILENAME).write_text("")

        self.configure_task()
        self.assertTrue(self.task.task_succeeded(0, directory))

    def test_upload_artifacts(self):
        """upload_artifact() and relation_create() is called."""
        exec_dir = self.create_temporary_directory()

        # Create file that will be attached when uploading the artifacts
        blhc_output = exec_dir / self.task.CAPTURE_OUTPUT_FILENAME
        blhc_output.write_text("NONVERBOSE BUILD:    Compiling gkrust\n")

        # Used to verify the relations
        self.task._source_artifacts_ids = [1]

        # Debusine.upload_artifact is mocked to verify the call only
        debusine_mock = self.mock_debusine()

        workspace_name = "testing"

        uploaded_artifacts = [
            RemoteArtifact(id=10, workspace=workspace_name),
        ]

        debusine_mock.upload_artifact.side_effect = uploaded_artifacts

        # self.task.workspace is set by the Worker
        # and is the workspace that downloads the artifact
        # containing the files needed for Blhc
        self.task.workspace = workspace_name

        # The worker set self.task.work_request of the task
        work_request = 147
        self.task.work_request = work_request

        self.task.upload_artifacts(exec_dir, execution_success=True)

        # Debusine Mock upload_artifact expected calls
        upload_artifact_calls = []
        blhc_artifact = BlhcArtifact.create(blhc_output=blhc_output)
        blhc_artifact.data["summary"] = "blhc output data"

        upload_artifact_calls.append(
            call(
                blhc_artifact,
                workspace=workspace_name,
                work_request=work_request,
            )
        )

        # Debusine mock relation_create expected calls
        relation_create_calls = []
        for uploaded_artifact, source_artifact_id in itertools.product(
            uploaded_artifacts, self.task._source_artifacts_ids
        ):
            relation_create_calls.append(
                call(uploaded_artifact.id, source_artifact_id, "relates-to")
            )

        # Assert that the artifacts were uploaded and relations created
        debusine_mock.upload_artifact.assert_has_calls(upload_artifact_calls)
        debusine_mock.relation_create.assert_has_calls(relation_create_calls)

    def test_execute(self):
        """Test full (mocked) execution."""
        # Full execution
        self.configure_task(override={"input": {'artifact_id': 1}})
        download_directory = self.create_temporary_directory()

        with mock.patch.object(
            self.task, "fetch_artifact", autospec=True, return_value=True
        ) as mocked:
            self.assertTrue(self.task.fetch_input(download_directory))
            mocked.assert_any_call(1, download_directory)

        f1_contents = "Compiling gkrust v0.1.0 (/build/rust)"
        (file1 := download_directory / "file.build").write_text(f1_contents)

        self.patch_get_blhc_version("0.12")
        self.assertTrue(self.task.configure_for_execution(download_directory))
        self.assertEqual(self.task._blhc_target, file1)
        self.assertEqual(
            self.task._cmdline(),
            [
                "blhc",
                "--debian",
                str(file1),
            ],
        )

        # Create file that will be attached when uploading the artifacts
        blhc_output = download_directory / self.task.CAPTURE_OUTPUT_FILENAME
        blhc_output.write_text(
            "NONVERBOSE BUILD:    Compiling gkrust v0.1.0 (/build/rust)\n"
        )

        with mock.patch.object(
            self.task, "upload_artifacts", autospec=True
        ) as mocked:
            self.assertTrue(
                self.task.upload_artifacts(
                    download_directory, execution_success=True
                )
            )
