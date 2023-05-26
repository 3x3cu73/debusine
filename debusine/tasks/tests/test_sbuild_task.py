# Copyright 2021-2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the sbuild task support on the worker client."""
import itertools
from pathlib import Path
from typing import Optional, Tuple
from unittest import TestCase, mock
from unittest.mock import MagicMock, call

import debian.deb822 as deb822

from debusine.client.debusine import Debusine
from debusine.client.local_artifact import (
    ChangesFileForBinaryUpload,
    PackageBuildLog,
    PackageConfigForBuildLog,
    ValidationFailedLog,
)
from debusine.client.models import RemoteArtifact
from debusine.tasks import TaskConfigError
from debusine.tasks._task_mixins import FetchBuildUploadMixin
from debusine.tasks.sbuild import Sbuild
from debusine.test import TestHelpersMixin
from debusine.test.utils import create_artifact_response
from debusine.utils import calculate_hash


class SbuildTaskTests(TestHelpersMixin, TestCase):
    """Test the SbuildTask class."""

    SAMPLE_TASK_DATA = {
        "input": {
            "source_package_url": (
                "http://deb.debian.org/pool/pillow_8.1.2+dfsg-0.3.dsc"
            )
        },
        "distribution": "bullseye",
        "host_architecture": "amd64",
        "build_components": [
            "any",
            "all",
        ],
        "sbuild_options": [
            "--post-build-commands=/usr/local/bin/post-process %SBUILD_CHANGES",
        ],
    }

    def setUp(self):
        """
        Set a path to the ontology files used in the debusine tests.

        If the worker is moved to a separate source package, this will
        need to be updated.
        """
        self.task = Sbuild()

        self.task._sbuild_package = (
            "http://deb.debian.org/debian/pool/main/h/hello/hello_2.10-2.dsc"
        )

        self.task.logger.disabled = True

        self.task.configure(self.configuration("amd64", ["any"]))

        task_call_schroot_list_patcher = mock.patch.object(
            self.task, "_call_schroot_list"
        )
        self.schroot_list_mock = task_call_schroot_list_patcher.start()
        self.schroot_list_mock.return_value = "chroot:bullseye-amd64-sbuild"
        self.addCleanup(task_call_schroot_list_patcher.stop)

        task_call_dpkg_architecture_patcher = mock.patch.object(
            self.task, "_call_dpkg_architecture"
        )
        self.dpkg_architecture_mock = (
            task_call_dpkg_architecture_patcher.start()
        )
        self.dpkg_architecture_mock.return_value = "amd64"
        self.addCleanup(task_call_dpkg_architecture_patcher.stop)

    def mock_cmdline(self, cmdline: list):
        """Patch self.task to return cmdline."""
        patcher = mock.patch.object(self.task, "_cmdline")
        self.cmdline_mock = patcher.start()
        self.cmdline_mock.return_value = cmdline
        self.addCleanup(patcher.stop)

    def configure_task(
        self, task_data: dict = None, override: dict = None, remove: list = None
    ):
        """Run self.task.configure(task_data) with different inputs."""
        if task_data is None:
            task_data = self.SAMPLE_TASK_DATA.copy()
        if override:
            for key, value in override.items():
                task_data[key] = value
        if remove:
            for key in remove:
                task_data.pop(key, None)
        self.task.configure(task_data)

    def test_configure_with_unknown_data(self):
        """
        Configure fails if a non-recognised key is in task_data.

        Sbuild.TASK_DATA_SCHEMA has "additionalProperties": False.
        """
        with self.assertRaises(TaskConfigError):
            self.configure_task(override={"extra_field": "extra_value"})

    def test_configure_fails_with_missing_required_data(self):
        """Configure fails with missing required keys in task_data."""
        for key in ("input", "distribution", "host_architecture"):
            with self.subTest(f"Configure with key {key} missing"):
                with self.assertRaises(TaskConfigError):
                    self.configure_task(remove=[key])

    def test_configure_fails_with_missing_source_package_url(self):
        """Configure fails with missing source_package_url."""
        task_data = self.SAMPLE_TASK_DATA.copy()
        task_data["input"] = task_data["input"].copy()
        del task_data["input"]["source_package_url"]

        with self.assertRaises(TaskConfigError):
            self.configure_task(task_data=task_data)

    def test_configure_sets_default_values(self):
        """Optional task data have good default values."""
        self.configure_task(remove=["build_components", "sbuild_options"])

        self.assertEqual(self.task.data.get("build_components"), ["any"])
        self.assertEqual(self.task.data.get("sbuild_options"), [])

    def test_configure_fails_with_bad_build_components(self):
        """Configure fails with invalid build components."""
        with self.assertRaises(TaskConfigError):
            self.configure_task(override={"build_components": ["foo", "any"]})

    def test_update_chroots_list_skips_non_desired_chroots(self):
        """source:foo and non foo-sbuild chroots are ignored."""
        self.schroot_list_mock.return_value = (
            "source:jessie-amd64-sbuild\nchroot:buster-amd64\n"
            "chroot:wanted-sbuild"
        )

        self.task._update_chroots_list()
        self.task._update_chroots_list()  # second call triggers no-op branch

        self.assertEqual(self.task.chroots, ["wanted"])

    def test_cmdline_starts_with_sbuild_no_clean(self):
        """Test fixed command line parameters."""
        self.configure_task()

        cmdline = self.task._cmdline()

        self.assertEqual(cmdline[0], "sbuild")
        self.assertEqual(cmdline[1], "--no-clean")

    def test_cmdline_ends_with_sbuild_package(self):
        """Source package .dsc file is last parameter."""
        cmdline = self.task._cmdline()

        self.assertEqual(cmdline[-1], self.task._sbuild_package)

    def test_cmdline_contains_arch_parameter(self):
        """Ensure --arch parameter is computed from data."""
        self.schroot_list_mock.return_value = "chroot:bullseye-mipsel-sbuild"
        self.configure_task(override={"host_architecture": "mipsel"})
        cmdline = self.task._cmdline()

        self.assertIn("--arch=mipsel", cmdline)

    def test_cmdline_contains_dist_parameter(self):
        """Ensure --dist parameter is computed from data."""
        self.schroot_list_mock.return_value = "chroot:jessie-amd64-sbuild"
        self.configure_task(override={"distribution": "jessie"})

        cmdline = self.task._cmdline()

        self.assertIn("--dist=jessie", cmdline)

    def test_cmdline_translation_of_build_components(self):
        """Test handling of build components."""
        option_mapping = {
            "any": ["--arch-any", "--no-arch-any"],
            "all": ["--arch-all", "--no-arch-all"],
            "source": ["--source", "--no-source"],
        }
        keywords = option_mapping.keys()
        for combination in itertools.chain(
            itertools.combinations(keywords, 1),
            itertools.combinations(keywords, 2),
            itertools.combinations(keywords, 3),
        ):
            with self.subTest(f"Test build_components={combination}"):
                self.configure_task(
                    override={"build_components": list(combination)}
                )
                cmdline = self.task._cmdline()
                for key, value in option_mapping.items():
                    if key in combination:
                        self.assertIn(value[0], cmdline)
                        self.assertNotIn(value[1], cmdline)
                    else:
                        self.assertNotIn(value[0], cmdline)
                        self.assertIn(value[1], cmdline)

    def test_cmdline_contains_sbuild_options(self):
        """Ensure sbuild_options are passed just before source package url."""
        self.configure_task(override={"sbuild_options": ["--foobar"]})

        cmdline = self.task._cmdline()

        self.assertEqual("--foobar", cmdline[-2])

    def test_execute_fails_with_unsupported_distribution(self):
        """execute() fails when the requested distribution is unsupported."""
        # Default mocked setup only support bullseye
        self.configure_task(override={"distribution": "jessie"})
        with self.assertRaises(TaskConfigError):
            self.task.execute()

    def test_execute_fails_with_no_available_chroots(self):
        """execute() fails when no sbuild chroots are available."""
        self.schroot_list_mock.return_value = ""
        self.configure_task()
        with self.assertRaises(TaskConfigError):
            self.task.execute()

    def patch_temporary_directory(self) -> Path:
        """Patch sbuild.tempfile.TemporaryDirectory to return a temp dir."""
        temporary_directory = self.create_temporary_directory()

        patcher = mock.patch.object(
            self.task, "_temporary_directory", autospec=True
        )
        temporary_directory_mock = patcher.start()
        temporary_directory_mock.return_value = temporary_directory
        self.addCleanup(patcher.stop)

        return temporary_directory

    def run_execute(self, cmdline: list[str]):
        """Run Sbuild.execute() mocking cmdline. Return execute()."""
        self.mock_cmdline(cmdline)

        temporary_directory = self.patch_temporary_directory()
        self.write_dsc_file(temporary_directory / "hello.dsc")
        (temporary_directory / "log.build").write_text("log file")

        self.patch_sbuild_upload_artifacts()

        self.configure_task()

        return self.task.execute()

    def test_execute_returns_true(self):
        """
        The execute method returns True when cmd returns 0.

        check_build_consistency also returned True.

        Assert that check_build_consistency() was called.
        """
        check_build_consistency_mocked = (
            self.patch_sbuild_check_build_consistency()
        )
        check_build_consistency_mocked.return_value = True
        self.assertTrue(self.run_execute(["true"]))

        check_build_consistency_mocked.assert_called()

    def test_execute_check_build_consistency_error_returns_false(self):
        """
        execute() method returns False: check_build_consistency returned False.

        Assert check_build_consistency() was called.
        """
        check_build_consistency_mocked = (
            self.patch_sbuild_check_build_consistency()
        )
        check_build_consistency_mocked.return_value = False

        self.assertFalse(self.run_execute(["true"]))

        check_build_consistency_mocked.assert_called()

    def test_execute_returns_false(self):
        """
        The execute method returns False when cmd returns 1.

        Assert check_build_consistency() was not called.
        """
        check_build_consistency_mocked = (
            self.patch_sbuild_check_build_consistency()
        )

        self.assertFalse(self.run_execute(["false"]))

        check_build_consistency_mocked.assert_not_called()

    def patch_sbuild_debusine(self) -> MagicMock:
        """Patch self.task.debusine. Return mock."""
        patcher = mock.patch.object(self.task, "debusine", autospec=Debusine)
        mocked = patcher.start()
        self.addCleanup(patcher.stop)

        return mocked

    def patch_sbuild_upload_artifacts(self):
        """Patch self.task.upload_artifacts."""
        patcher = mock.patch.object(
            self.task, "upload_artifacts", autospec=True
        )
        mocker = patcher.start()
        self.addCleanup(patcher.stop)
        return mocker

    def patch_sbuild_check_build_consistency(self):
        """Patch self.task.check_build_consistency."""
        patcher = mock.patch.object(
            self.task, "check_build_consistency", autospec=True
        )
        mocker = patcher.start()
        self.addCleanup(patcher.stop)
        return mocker

    def test_execute_call_upload_artifacts(self):
        """execute() call upload_artifacts()."""
        self.mock_cmdline(["true"])

        self.configure_task()

        execute_directory = self.create_temporary_directory()
        download_directory = self.create_temporary_directory()

        patcher = mock.patch.object(
            self.task, "_temporary_directory", autospec=True
        )
        temporary_directory_mock = patcher.start()
        temporary_directory_mock.return_value.__enter__.side_effect = [
            execute_directory,
            download_directory,
        ]
        self.addCleanup(patcher.stop)

        upload_artifacts_mocked = self.patch_sbuild_upload_artifacts()
        self.patch_sbuild_check_build_consistency().return_value = True

        self.task.configure_for_build(execute_directory, download_directory)
        self.task.execute()

        self.assertEqual(upload_artifacts_mocked.call_count, 1)
        upload_artifacts_mocked.assert_called_with(
            execute_directory, build_success=True
        )

    def test_execute_does_not_call_build(self):
        """execute() not call build(): configure_for_build() returned False."""
        self.configure_task()

        temporary_directory = self.patch_temporary_directory()

        patcher_configure = mock.patch.object(self.task, "configure_for_build")
        configure_for_build_mocked = patcher_configure.start()
        configure_for_build_mocked.return_value = False
        self.addCleanup(patcher_configure.stop)

        patcher_build = mock.patch.object(self.task, "build")
        build_mocked = patcher_build.start()
        self.addCleanup(patcher_build.stop)

        upload_artifacts_mocked = self.patch_sbuild_upload_artifacts()

        self.task.execute()

        build_mocked.assert_not_called()
        upload_artifacts_mocked.assert_called_with(
            temporary_directory, build_success=False
        )

    def test_analyze_worker(self):
        """Test the analyze_worker() method."""
        self.schroot_list_mock.return_value = "chroot:jessie-arm64-sbuild"
        self.dpkg_architecture_mock.return_value = "mipsel"

        metadata = self.task.analyze_worker()

        self.assertEqual(metadata["sbuild:chroots"], ["jessie-arm64"])
        self.assertEqual(metadata["sbuild:host_architecture"], "mipsel")

    def worker_metadata(self):
        """Return worker_metadata with sbuild:version=self.task.TASK_VERSION."""
        return {
            "sbuild:version": self.task.TASK_VERSION,
            "sbuild:chroots": ["bullseye-amd64"],
            "sbuild:host_architecture": "amd64",
        }

    def test_can_run_on_good_case(self):
        """Ensure can_run_on returns True if all conditions are met."""
        worker_metadata = self.worker_metadata()
        self.configure_task()

        self.assertTrue(self.task.can_run_on(worker_metadata))

    def test_can_run_mismatched_task_version(self):
        """Ensure can_run_on returns False for mismatched versions."""
        worker_metadata = self.worker_metadata()
        worker_metadata["sbuild:version"] += 1
        self.configure_task()

        self.assertFalse(self.task.can_run_on(worker_metadata))

    def test_can_run_chroot_not_available(self):
        """Ensure can_run_on returns False when needed chroot is not there."""
        worker_metadata = self.worker_metadata()
        worker_metadata["sbuild:chroots"] = ["jessie-arm64"]
        self.configure_task()

        self.assertFalse(self.task.can_run_on(worker_metadata))

    def test_can_run_missing_distribution(self):
        """can_run_on returns False if sbuild:chroots is not in the metadata."""
        self.configure_task()

        self.assertFalse(self.task.can_run_on({"sbuild:version": 1}))

    def test_upload_artifacts_no_deb_files(self):
        """upload_artifacts() does not try to upload deb files."""
        temp_directory = self.create_temporary_directory()

        debusine_mock = self.patch_sbuild_debusine()

        # Add log.build file: the PackageBuildLog is created
        dsc = self.write_dsc_file(temp_directory / "hello.dsc")
        (log_file := temp_directory / "log.build").write_text("log file")

        # Add .changes file: ChangesFileForBinaryUpload is created
        changes_file = temp_directory / "python-network.changes"

        (file1 := temp_directory / "package.deb").write_text("test")

        self.write_changes_file(changes_file, [file1])

        self.task.upload_artifacts(temp_directory, build_success=True)

        self.assertEqual(debusine_mock.upload_artifact.call_count, 2)

        debusine_mock.upload_artifact.assert_has_calls(
            [
                call(
                    PackageBuildLog.create(
                        file=log_file,
                        source=dsc["Source"],
                        version=dsc["Version"],
                    ),
                    workspace=self.task._workspace,
                    work_request=None,
                ),
                call(
                    ChangesFileForBinaryUpload.create(file=changes_file),
                    workspace=self.task._workspace,
                    work_request=None,
                ),
            ]
        )

    def test_upload_artifacts_build_failure(self):
        """upload_artifacts() uploads only the .build file: build failed."""
        temp_directory = self.create_temporary_directory()

        debusine_mock = self.patch_sbuild_debusine()

        # Add log.build file
        dsc = self.write_dsc_file(temp_directory / "hello.dsc")
        (log_file := temp_directory / "log.build").write_text("log file")

        self.task.work_request = 5

        self.task.upload_artifacts(temp_directory, build_success=False)

        # Only one artifact is uploaded: PackageBuildLog
        # (because build_success=False)
        self.assertEqual(debusine_mock.upload_artifact.call_count, 1)

        debusine_mock.upload_artifact.assert_has_calls(
            [
                call(
                    PackageBuildLog.create(
                        file=log_file,
                        source=dsc["Source"],
                        version=dsc["Version"],
                    ),
                    workspace=self.task._workspace,
                    work_request=self.task.work_request,
                )
            ]
        )

    def test_upload_validation_errors(self):
        """upload_artifacts() does not try to upload deb files."""
        build_directory = self.create_temporary_directory()

        debusine_mock = self.patch_sbuild_debusine()

        # Add log.build file: the PackageBuildLog is created
        dsc_data = self.write_dsc_file(build_directory / "hello.dsc")

        (build_file := build_directory / "file.build").write_text("the build")

        # Add .changes file: ChangesFileForBinaryUpload is created
        changes_file = build_directory / "python-network.changes"

        # Add validation failed log
        validation_log_file = (
            build_directory / Sbuild._VALIDATION_ERRORS_LOG_NAME
        )
        validation_log_file_contents = "this is some log file with errors"
        validation_log_file.write_text(validation_log_file_contents)

        # Add *.deb file
        (file1 := build_directory / "package.deb").write_text("test")
        self.write_changes_file(changes_file, [file1])

        file1.write_text("Hash will be unexpected")

        validation_failed_log_remote_id = 25
        debusine_mock.upload_artifact.return_value = RemoteArtifact(
            id=validation_failed_log_remote_id, workspace="Test"
        )

        # Upload the artifacts
        self.task.upload_artifacts(build_directory, build_success=True)

        source = dsc_data["Source"]
        version = dsc_data["Version"]

        calls = [
            call(
                ValidationFailedLog.create(file=validation_log_file),
                workspace=self.task._workspace,
                work_request=None,
            ),
            call(
                PackageBuildLog.create(
                    file=build_file, source=source, version=version
                ),
                workspace=self.task._workspace,
                work_request=None,
            ),
            call(
                ChangesFileForBinaryUpload.create(file=changes_file),
                workspace=self.task._workspace,
                work_request=None,
            ),
        ]

        debusine_mock.upload_artifact.assert_has_calls(calls)
        self.assertEqual(debusine_mock.upload_artifact.call_count, len(calls))

    def test_fetch_download_artifact(self):
        """
        fetch() call to debusine.download_artifact().

        fetch() set self.task._source_workspace to the artifact's workspace.
        """
        artifact_id = 17
        workspace = "test"
        self.configure_task(override={"input": {"artifact_id": artifact_id}})
        build_directory = self.create_temporary_directory()

        download_artifact_mock = self.patch_sbuild_debusine().download_artifact
        download_artifact_mock.return_value = create_artifact_response(
            id=artifact_id, workspace=workspace
        )

        self.task.fetch(build_directory)

        download_artifact_mock.assert_called_with(
            artifact_id, build_directory, tarball=False, silent=True
        )

        self.assertEqual(self.task._source_workspace, workspace)

    def test_configure_for_build_set_sbuild_package_from_source_url(self):
        """fetch() set Sbuild._sbuild_package = source_package_url."""
        build_directory = self.create_temporary_directory()
        download_directory = self.create_temporary_directory()

        url = self.task.data["input"]["source_package_url"]
        self.task.configure_for_build(build_directory, download_directory)

        self.assertIsNone(self.task._dsc_file)
        self.assertEqual(self.task._sbuild_package, url)

    def test_configure_for_build_set_sbuild_package_from_artifact_id(self):
        """configure_for_build() set _sbuild_package and _workspace."""
        build_directory = self.create_temporary_directory()
        download_directory = self.create_temporary_directory()

        self.task.data["input"] = {"artifact_id": 17}
        self.task._source_workspace = "test"

        (dsc_file := download_directory / "hello.dsc").write_text("")

        self.task.configure_for_build(build_directory, download_directory)

        self.assertEqual(self.task._dsc_file, dsc_file)
        self.assertEqual(self.task._sbuild_package, str(dsc_file))
        self.assertEqual(self.task._workspace, self.task._source_workspace)

    def test_configure_for_build_from_artifact_id_error_no_dsc(self):
        """configure_for_build() write log file and return False."""
        build_directory = self.create_temporary_directory()
        download_directory = self.create_temporary_directory()
        source_artifact_id = 17

        self.task.data["input"] = {"artifact_id": source_artifact_id}

        self.assertFalse(
            self.task.configure_for_build(build_directory, download_directory)
        )

        self.assertEqual(self.task._source_artifact_id, source_artifact_id)

        log_file_contents = (
            build_directory / self.task._CONFIG_FOR_BUILD_LOG_NAME
        ).read_text()

        self.assertEqual(
            log_file_contents, "There must be one *.dsc file. Current files: []"
        )

    def test_configure_for_build_from_artifact_id_error_too_many_dscs(self):
        """configure_for_build() raise TaskConfigForBuildError."""
        build_directory = self.create_temporary_directory()
        download_directory = self.create_temporary_directory()

        (dsc_file1 := download_directory / "file1.dsc").write_text("")
        (dsc_file2 := download_directory / "file2.dsc").write_text("")

        dsc_files = sorted([str(dsc_file1), str(dsc_file2)])

        self.task.data["input"] = {"artifact_id": 17}

        self.assertFalse(
            self.task.configure_for_build(build_directory, download_directory)
        )

        log_file_contents = (
            build_directory / self.task._CONFIG_FOR_BUILD_LOG_NAME
        ).read_text()

        self.assertEqual(
            log_file_contents,
            f"There must be one *.dsc file. Current files: {dsc_files}",
        )

    def patch_upload_package_build_log(self) -> MagicMock:
        """Patch self.task._upload_package_build_log. Return its mock."""
        patcher = mock.patch.object(
            self.task, "_upload_package_build_log", autospec=True
        )
        mocked = patcher.start()
        self.addCleanup(patcher.stop)
        return mocked

    def test_upload_artifacts_create_relation_build_log_to_source(self):
        """upload_artifacts() create relation from build log to source."""
        temp_directory = self.create_temporary_directory()

        # Add log.build file
        self.write_dsc_file(temp_directory / "hello.dsc")

        self.task._source_artifact_id = 8

        upload_package_build_log_mocked = self.patch_upload_package_build_log()
        upload_package_build_log_mocked.return_value = RemoteArtifact(
            id=7, workspace="not-relevant"
        )

        (temp_directory / "log.build").write_text("the log file")

        debusine_mock = self.patch_sbuild_debusine()

        self.task.upload_artifacts(temp_directory, build_success=False)

        debusine_mock.relation_create.assert_called_with(
            upload_package_build_log_mocked.return_value.id,
            self.task._source_artifact_id,
            "relates-to",
        )

    def test_upload_artifacts_search_for_dsc_file(self):
        """
        upload_artifacts() is called with _dsc_file already set.

        The .dsc file was set by configure_for_build().
        """
        build_directory = self.create_temporary_directory()
        dsc_file = build_directory / "hello.dsc"

        self.task._dsc_file = dsc_file

        dsc_data = self.write_dsc_file(dsc_file)

        upload_package_build_log_mocked = self.patch_upload_package_build_log()

        self.task.upload_artifacts(build_directory, build_success=False)

        upload_package_build_log_mocked.assert_called_with(
            build_directory, dsc_data["Source"], dsc_data["Version"]
        )

    def test_upload_artifacts_no_dsc_file(self):
        """
        upload_artifacts() called without an existing .dsc file.

        Assert it uploads configure_log and _VALIDATION_ERRORS_LOG_NAME.
        """
        build_directory = self.create_temporary_directory()

        config_build_log = build_directory / Sbuild._CONFIG_FOR_BUILD_LOG_NAME
        config_build_log.write_text("Config build log")

        validation_errors = build_directory / Sbuild._VALIDATION_ERRORS_LOG_NAME
        validation_errors.write_text("Validation errors file")

        debusine_mock = self.patch_sbuild_debusine()

        self.task.upload_artifacts(build_directory, build_success=False)

        workspace = self.task._workspace

        expected_upload_artifact_calls = [
            call(
                PackageConfigForBuildLog.create(file=config_build_log),
                workspace=workspace,
                work_request=self.task.work_request,
            ),
            call(
                ValidationFailedLog.create(file=validation_errors),
                workspace=workspace,
                work_request=self.task.work_request,
            ),
        ]

        self.assertEqual(
            debusine_mock.upload_artifact.call_count,
            len(expected_upload_artifact_calls),
        )
        debusine_mock.upload_artifact.assert_has_calls(
            expected_upload_artifact_calls
        )

    def test_upload_artifacts(self):
        """upload_artifacts() call upload_artifact() with the artifacts."""
        temp_directory = self.create_temporary_directory()

        # Add config for build log
        (
            config_for_build_log := temp_directory
            / Sbuild._CONFIG_FOR_BUILD_LOG_NAME
        ).write_text("test")

        # Add log.build file: the PackageBuildLog is uploaded
        dsc_file = temp_directory / "hello.dsc"

        dsc_data = self.write_dsc_file(dsc_file)

        (log_file := temp_directory / "log.build").write_text("the log file")

        debusine_mock = self.patch_sbuild_debusine()

        # Add two files: BinaryPackages is uploaded with them
        (file1 := temp_directory / "hello_amd64.deb").write_text("deb")
        (file2 := temp_directory / "hello_amd64.udeb").write_text("udeb")

        # Add .changes file: ChangesFileForBinaryUpload is uploaded
        changes_file = temp_directory / "python-network.changes"
        self.write_changes_file(changes_file, [file1, file2])

        self.task.work_request = 8

        self.task.upload_artifacts(temp_directory, build_success=True)

        workspace = self.task._workspace

        expected_upload_artifact_calls = [
            call(
                PackageConfigForBuildLog.create(file=config_for_build_log),
                workspace=workspace,
                work_request=self.task.work_request,
            ),
            call(
                PackageBuildLog.create(
                    file=log_file,
                    source=dsc_data["Source"],
                    version=dsc_data["Version"],
                ),
                workspace=workspace,
                work_request=self.task.work_request,
            ),
            call(
                ChangesFileForBinaryUpload.create(file=changes_file),
                workspace=workspace,
                work_request=self.task.work_request,
            ),
            call(
                Sbuild._create_binary_package_local_artifact(
                    temp_directory,
                    dsc=self.task._read_dsc(dsc_file),
                    suffixes=[".deb", ".udeb"],
                ),
                workspace=workspace,
                work_request=self.task.work_request,
            ),
        ]
        self.assertEqual(
            debusine_mock.upload_artifact.call_count,
            len(expected_upload_artifact_calls),
        )
        debusine_mock.upload_artifact.assert_has_calls(
            expected_upload_artifact_calls
        )

        # Ensure that _upload_artifacts() tried to create relations
        # (the exact creation of relations is tested in
        # test_create_relations).
        self.assertGreaterEqual(debusine_mock.relation_create.call_count, 1)

    def create_remote_binary_packages_relations(
        self,
    ) -> dict[str, RemoteArtifact]:
        """
        Create RemoteArtifacts and call Sbuild method to create relations.

        Call self.task._create_remote_binary_packages_relations().

        :return: dictionary with the remote artifacts.
        """  # noqa: D402
        workspace = "debian"
        artifacts = {
            "build_log": RemoteArtifact(id=1, workspace=workspace),
            "binary_upload": RemoteArtifact(id=2, workspace=workspace),
            "binary_package": RemoteArtifact(id=3, workspace=workspace),
        }
        self.task._create_remote_binary_packages_relations(
            artifacts["build_log"],
            artifacts["binary_upload"],
            [artifacts["binary_package"]],
        )

        return artifacts

    def assert_create_remote_binary_packages_relations(
        self,
        debusine_mock,
        artifacts: dict[str, RemoteArtifact],
        *,
        source_artifact_id: Optional[int],
    ):
        """Assert that debusine_mock.relation_create was called correctly."""
        expected_relation_create_calls = [
            call(
                artifacts["build_log"].id,
                artifacts["binary_package"].id,
                "relates-to",
            ),
            call(
                artifacts["binary_upload"].id,
                artifacts["binary_package"].id,
                "extends",
            ),
            call(
                artifacts["binary_upload"].id,
                artifacts["binary_package"].id,
                "relates-to",
            ),
        ]

        if source_artifact_id is not None:
            expected_relation_create_calls.append(
                call(
                    artifacts["binary_package"].id,
                    self.task._source_artifact_id,
                    "built-using",
                )
            )

        self.assertEqual(
            debusine_mock.relation_create.call_count,
            len(expected_relation_create_calls),
        )

        debusine_mock.relation_create.assert_has_calls(
            expected_relation_create_calls, any_order=True
        )

    def test_create_relations(self):
        """create_relations() call relation_create()."""
        for source_package_id in [None, 9]:
            with self.subTest(source_package_id=source_package_id):
                debusine_mock = self.patch_sbuild_debusine()

                self.task._source_artifact_id = source_package_id

                artifacts = self.create_remote_binary_packages_relations()

                self.assert_create_remote_binary_packages_relations(
                    debusine_mock,
                    artifacts,
                    source_artifact_id=source_package_id,
                )

    @staticmethod
    def configuration(host_architecture: str, build_components: list[str]):
        """Return configuration with host_architecture and build_components."""
        return {
            "input": {
                "source_package_url": "http://deb.debian.org/pool/"
                "pillow_8.1.2+dfsg-0.3.dsc"
            },
            "distribution": "bullseye",
            "host_architecture": host_architecture,
            "build_components": build_components,
            "sbuild_options": [
                "--post-build-commands="
                "/usr/local/bin/post-process %SBUILD_CHANGES"
            ],
        }

    @staticmethod
    def create_deb_udeb_files(directory: Path, *, architecture: str) -> None:
        """Create deb and udeb files for architecture."""
        (directory / f"hello_{architecture}.deb").write_text("deb")
        (directory / f"hello_{architecture}.udeb").write_text("udeb")

    def create_and_upload_binary_packages(
        self,
        host_architecture: str,
        build_components: list[str],
        *,
        create_debs_for_architectures: list[str],
    ) -> (MagicMock, Path):
        """
        Set environment and call Sbuild._upload_binary_packages().

        Return debusine.upload_artifact mock and Path with the files.
        """
        temp_directory = self.create_temporary_directory()

        dsc_file = temp_directory / "file.dsc"

        self.write_dsc_file(dsc_file)

        for architecture in create_debs_for_architectures:
            self.create_deb_udeb_files(
                temp_directory, architecture=architecture
            )

        self.task.configure(
            self.configuration(host_architecture, build_components)
        )

        dsc = self.task._read_dsc(dsc_file)

        debusine_mock = self.patch_sbuild_debusine()

        self.task._upload_binary_packages(temp_directory, dsc)

        return debusine_mock.upload_artifact, temp_directory

    def assert_upload_binary_packages_with_files(
        self, upload_artifact_mock: MagicMock, files: list[set[Path]]
    ):
        """
        Assert debusine.upload_artifact() was called with expected artifacts.

        Assert that the number of calls in upload_artifact_mock is the same
        as len(files); and assert that the file names on each upload_artifact()
        are the expected ones (files[i]).
        """
        self.assertEqual(upload_artifact_mock.call_count, len(files))

        for call_args, files in zip(upload_artifact_mock.call_args_list, files):
            expected_filenames = set(file.name for file in files)
            self.assertEqual(call_args[0][0].files.keys(), expected_filenames)

    def test_upload_binary_packages_build_components_any(self):
        r"""
        upload_binary_packages() upload \*_host.deb packages.

        build_components()
        """
        (
            upload_artifact_mock,
            temp_directory,
        ) = self.create_and_upload_binary_packages(
            "amd64", ["any"], create_debs_for_architectures=["amd64", "all"]
        )

        expected_files = temp_directory.glob("*_amd64.*deb")

        self.assert_upload_binary_packages_with_files(
            upload_artifact_mock, [expected_files]
        )

    def test_upload_binary_packages_build_components_all(self):
        r"""
        upload_binary_packages() upload \*_all.deb packages.

        build_components is "all". All packages are created (host and all)
        but only \*_all.deb are uploaded.
        """
        (
            upload_artifact_mock,
            temp_directory,
        ) = self.create_and_upload_binary_packages(
            "amd64", ["all"], create_debs_for_architectures=["amd64", "all"]
        )

        expected_files = temp_directory.glob("*_all.*deb")

        self.assert_upload_binary_packages_with_files(
            upload_artifact_mock, [expected_files]
        )

    def test_upload_binary_packages_build_components_any_all(self):
        r"""upload_binary_packages() upload \*_host.deb and \*_all.deb files."""
        (
            upload_artifact_mock,
            temp_directory,
        ) = self.create_and_upload_binary_packages(
            "amd64",
            ["any", "all"],
            create_debs_for_architectures=["amd64", "all"],
        )

        expected_files_amd64 = temp_directory.glob("*_amd64.*deb")
        expected_files_all = temp_directory.glob("*_all.*deb")

        self.assert_upload_binary_packages_with_files(
            upload_artifact_mock, [expected_files_amd64, expected_files_all]
        )

    def test_upload_binary_packages_build_components_any_all_without_all(self):
        r"""
        upload_binary_packages() upload \*_host.deb packages.

        Only host architecture packages exist: only one package created.
        """
        (
            upload_artifact_mock,
            temp_directory,
        ) = self.create_and_upload_binary_packages(
            "amd64", ["any", "all"], create_debs_for_architectures=["amd64"]
        )

        expected_files_amd64 = temp_directory.glob("*_amd64.*deb")

        self.assert_upload_binary_packages_with_files(
            upload_artifact_mock, [expected_files_amd64]
        )

    def test_upload_config_for_build_log_no_upload(self):
        """upload_config_for_build_log() does not upload: no build log."""
        build_directory = self.create_temporary_directory()

        debusine_mock = self.patch_sbuild_debusine()

        self.task._upload_config_for_build_log(build_directory)

        debusine_mock.upload_artifact.assert_not_called()

    def test_upload_config_for_build_log(self):
        """upload_config_for_build_log() does not upload: no build log."""
        build_directory = self.create_temporary_directory()

        workspace = "test"
        source_artifact_id = 24
        remote_artifact_id = 87
        work_request_id = 9

        self.task._workspace = workspace
        self.task._source_artifact_id = source_artifact_id

        debusine_mock = self.patch_sbuild_debusine()
        debusine_mock.upload_artifact.return_value = RemoteArtifact(
            id=remote_artifact_id, workspace=workspace
        )

        (
            build_log := build_directory / Sbuild._CONFIG_FOR_BUILD_LOG_NAME
        ).write_text("test")

        self.task.work_request = work_request_id

        self.task._upload_config_for_build_log(build_directory)

        package = PackageConfigForBuildLog.create(file=build_log)

        debusine_mock.upload_artifact.assert_called_with(
            package, workspace=workspace, work_request=work_request_id
        )

        debusine_mock.relation_create.assert_called_with(
            remote_artifact_id, source_artifact_id, "relates-to"
        )

    def test_check_build_consistency_no_errors(self):
        """check_build_consistency() return an empty list: no errors."""
        sbuild_directory = self.create_temporary_directory()

        (file1 := sbuild_directory / "file1.deb").write_text("First file")
        (file2 := sbuild_directory / "file2.deb").write_text("Second file")

        # build_file does not cause any error
        (
            build_file := sbuild_directory
            / "hello_2.10-2_amd64-2023-05-08T10:04:40Z.build"
        ).write_text("the build file")

        # build_directory does not cause any error
        (sbuild_directory / "hello_2.10-2_amd64.build").symlink_to(build_file)

        changes_file = sbuild_directory / "hello.changes"

        (sbuild_directory / "hello.dsc").write_text("")

        # File named Sbuild._CONFIG_FOR_BUILD_LOG_NAME is ignored
        # by Sbuild.check_build_consistency (the file can exist and is not
        # expected to be in the hello.changes file)
        (sbuild_directory / Sbuild._CONFIG_FOR_BUILD_LOG_NAME).write_text("t")

        self.write_changes_file(changes_file, [file1, file2])

        self.assertTrue(Sbuild.check_build_consistency(sbuild_directory))

        self.assertFalse(
            (sbuild_directory / Sbuild._VALIDATION_ERRORS_LOG_NAME).exists()
        )

    def test_check_build_consistency_missing_file(self):
        """check_build_consistency() return an error: one file is missing."""
        sbuild_directory = self.create_temporary_directory()

        (file1 := sbuild_directory / "file1.deb").write_text("First file")
        (file2 := sbuild_directory / "file2.deb").write_text("Second file")

        changes_file = sbuild_directory / "hello.changes"

        self.write_changes_file(changes_file, [file1, file2])

        file2.unlink()

        self.assertFalse(Sbuild.check_build_consistency(sbuild_directory))

        self.assertEqual(
            (sbuild_directory / Sbuild._VALIDATION_ERRORS_LOG_NAME).read_text(),
            f'File in .changes does not exist: "{file2.name}"',
        )

    def test_check_build_consistency_invalid_hash(self):
        """check_build_consistency() return an error: invalid hash."""
        sbuild_directory = self.create_temporary_directory()

        (file := sbuild_directory / "file1.deb").write_text("First file")
        expected_size = file.stat().st_size
        expected_sha256 = calculate_hash(file, "sha256").hex()
        expected_sha1 = calculate_hash(file, "sha1").hex()
        expected_md5 = calculate_hash(file, "md5").hex()

        changes_file = sbuild_directory / "hello.changes"

        self.write_changes_file(changes_file, [file])

        file.write_text("Something else")

        actual_size = file.stat().st_size
        actual_sha256 = calculate_hash(file, "sha256").hex()
        actual_sha1 = calculate_hash(file, "sha1").hex()
        actual_md5 = calculate_hash(file, "md5").hex()

        def format_error(
            hash_algo: str,
            filename: str,
            expected_hash: str,
            actual_hash: str,
            expected_size: int,
            actual_size: int,
        ):
            return (
                f'{hash_algo} for file {filename} does not match: '
                f'expected: {expected_hash} actual: {actual_hash}. '
                f'Size expected: {expected_size} actual: {actual_size}'
            )

        self.assertFalse(Sbuild.check_build_consistency(sbuild_directory))

        expected_errors = "\n".join(
            sorted(
                [
                    format_error(
                        "sha256",
                        file.name,
                        expected_sha256,
                        actual_sha256,
                        expected_size,
                        actual_size,
                    ),
                    format_error(
                        "sha1",
                        file.name,
                        expected_sha1,
                        actual_sha1,
                        expected_size,
                        actual_size,
                    ),
                    format_error(
                        "md5",
                        file.name,
                        expected_md5,
                        actual_md5,
                        expected_size,
                        actual_size,
                    ),
                ]
            )
        )

        self.assertEqual(
            (sbuild_directory / Sbuild._VALIDATION_ERRORS_LOG_NAME).read_text(),
            expected_errors,
        )

    def test_check_build_consistency_extra_file(self):
        """check_build_consistency() return an error: extra file."""
        build_directory = self.create_temporary_directory()
        changes_file = build_directory / "file.changes"

        (file1 := build_directory / "file1.deb").write_text("First file")

        self.write_changes_file(changes_file, [file1])

        (file2 := build_directory / "file2.deb").write_text("Second file")

        self.assertFalse(Sbuild.check_build_consistency(build_directory))

        self.assertEqual(
            (build_directory / Sbuild._VALIDATION_ERRORS_LOG_NAME).read_text(),
            f"Files in directory not referenced "
            f"in .changes: [\'{str(file2)}\']",
        )

    def setup_upload_validation_errors_file_test(
        self, *, source_artifact_id: Optional[int]
    ) -> Tuple[Path, MagicMock]:
        """Set up self.task and mock for _upload_validation_errors_file()."""
        build_directory = self.create_temporary_directory()
        log_file = build_directory / Sbuild._VALIDATION_ERRORS_LOG_NAME
        log_file.write_text("Log file")
        source_artifact_id = source_artifact_id

        self.task._workspace = "Some workspace"
        self.task.work_request = 78
        self.task._source_artifact_id = source_artifact_id

        debusine_mocked = self.patch_sbuild_debusine()

        debusine_mocked.upload_artifact.return_value = RemoteArtifact(
            id=88, workspace=self.task._workspace
        )

        return log_file, debusine_mocked

    def test_upload_validation_errors_file_with_relation(self):
        """_upload_validation_errors_file(): upload and create relation."""
        (
            log_file,
            debusine_mocked,
        ) = self.setup_upload_validation_errors_file_test(source_artifact_id=78)

        self.task._upload_validation_errors_file(log_file.parent)

        debusine_mocked.upload_artifact.assert_called_with(
            ValidationFailedLog.create(file=log_file),
            workspace=self.task._workspace,
            work_request=self.task.work_request,
        )
        debusine_mocked.relation_create.assert_called_with(
            debusine_mocked.upload_artifact.return_value.id,
            self.task._source_artifact_id,
            "relates-to",
        )

    def test_upload_validation_errors_file_without_relation(self):
        """_upload_validation_errors_file(): upload."""
        (
            log_file,
            debusine_mocked,
        ) = self.setup_upload_validation_errors_file_test(
            source_artifact_id=None
        )

        self.task._upload_validation_errors_file(log_file.parent)

        debusine_mocked.upload_artifact.assert_called_with(
            ValidationFailedLog.create(file=log_file),
            workspace=self.task._workspace,
            work_request=self.task.work_request,
        )

    def test_upload_validation_errors_file(self):
        """_upload_validation_errors_file(): upload and create relation."""
        build_directory = self.create_temporary_directory()
        log_file = build_directory / Sbuild._VALIDATION_ERRORS_LOG_NAME
        log_file.write_text("log file")

        workspace = "Some workspace"
        work_request = 78
        source_artifact_id = 12
        self.task._workspace = workspace
        self.task.work_request = work_request
        self.task._source_artifact_id = source_artifact_id

        debusine_mocked = self.patch_sbuild_debusine()

        remote_artifact_id = 88
        debusine_mocked.upload_artifact.return_value = RemoteArtifact(
            id=remote_artifact_id, workspace=workspace
        )

        self.task._upload_validation_errors_file(build_directory)

        debusine_mocked.upload_artifact.assert_called_with(
            ValidationFailedLog.create(file=log_file),
            workspace=workspace,
            work_request=work_request,
        )
        debusine_mocked.relation_create.assert_called_with(
            remote_artifact_id, source_artifact_id, "relates-to"
        )

    def test_upload_validation_errors_file_no_relation(self):
        """_upload_validation_errors_file(): upload but no relation created."""
        build_directory = self.create_temporary_directory()
        log_file = build_directory / Sbuild._VALIDATION_ERRORS_LOG_NAME
        log_file.write_text("Test")
        workspace = "Some workspace"
        work_request = 78
        self.task._workspace = workspace
        self.task.work_request = work_request

        debusine_mocked = self.patch_sbuild_debusine()

        remote_artifact_id = 88
        debusine_mocked.upload_artifact.return_value = RemoteArtifact(
            id=remote_artifact_id, workspace=workspace
        )

        self.task._upload_validation_errors_file(build_directory)

        debusine_mocked.upload_artifact.assert_called_with(
            ValidationFailedLog.create(file=log_file),
            workspace=workspace,
            work_request=work_request,
        )
        debusine_mocked.relation_create.assert_not_called()

    def test_read_dsc_file(self):
        """_read_dsc return a deb822.Dsc object: it was a valid Dsc file."""
        dsc_file = self.create_temporary_file()
        self.write_dsc_file(dsc_file)

        dsc = Sbuild._read_dsc(dsc_file)

        self.assertIsInstance(dsc, deb822.Dsc)

    def test_read_dsc_file_invalid(self):
        """_read_dsc return None: it was a not a valid Dsc file."""
        dsc_file = self.create_temporary_file(contents=b"invalid dsc file")

        dsc = Sbuild._read_dsc(dsc_file)

        self.assertIsNone(dsc)


class BuildUploadMixinTests(TestCase):
    """Tests for FetchBuildUploadMixin methods in isolation."""

    def test_temporary_directory(self):
        """
        _temporary_directory() return a directory.

        The directory is deleted when the context finishes.
        """
        with FetchBuildUploadMixin._temporary_directory() as temp_dir:
            self.assertIsInstance(temp_dir, Path)
            self.assertTrue(temp_dir.is_dir())
            self.assertTrue(
                temp_dir.name.startswith("debusine-fetch-build-upload-")
            )

        # Ensure the temporary directory is deleted after the context is exited
        self.assertFalse(temp_dir.exists())
