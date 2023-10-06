# Copyright 2023 The Debusine developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for classes in local_artifacts.py."""

import json
from pathlib import Path
from unittest import TestCase

import debian.deb822 as deb822

from debusine.artifacts import (
    BinaryPackages,
    BinaryUpload,
    LocalArtifact,
    PackageBuildLog,
    WorkRequestDebugLogs,
)
from debusine.artifacts.local_artifact import deb822dict_to_dict
from debusine.client.models import FileModel
from debusine.test import TestHelpersMixin


class LocalArtifactTests(TestHelpersMixin, TestCase):
    """Tests for LocalArtifact class."""

    def setUp(self):
        """Set up test."""
        self.category = "category"
        self.data = {"time": "24"}
        self.files = {}

        self.local_artifact = LocalArtifact(
            category=self.category,
            files=self.files,
            data=self.data,
        )

    def test_add_local_file_in_root(self):
        """add_local_file() add the file in .files."""
        file = self.create_temporary_file()
        self.local_artifact.add_local_file(file)

        self.assertEqual(
            self.local_artifact.files,
            {file.name: file},
        )

    def test_add_local_file_artifact_base_dir_does_not_exist(self):
        """add_local_file() raise ValueError: directory does not exist."""
        file = self.create_temporary_file()
        artifact_base_dir = Path("/does/not/exist")
        with self.assertRaisesRegex(
            ValueError,
            f'"{artifact_base_dir}" does not exist or is not a directory',
        ):
            self.local_artifact.add_local_file(
                file, artifact_base_dir=artifact_base_dir
            )

    def test_add_local_file_relative_to_artifact_base_dir_does_not_exist(self):
        """add_local_file() raise ValueError: filename does not exist."""
        artifact_base_dir = self.create_temporary_directory()
        filename = Path("README.txt")

        filename_absolute = artifact_base_dir / filename

        with self.assertRaisesRegex(
            ValueError, f'"{filename_absolute}" does not exist'
        ):
            self.local_artifact.add_local_file(
                filename, artifact_base_dir=artifact_base_dir
            )

    def test_add_local_file_absolute_does_not_exist(self):
        """add_local_file() raise ValueError: filename does not exist."""
        empty_dir = self.create_temporary_directory()

        filename = empty_dir / "a-file-does-not-exist.txt"

        with self.assertRaisesRegex(ValueError, f'"{filename}" does not exist'):
            self.local_artifact.add_local_file(filename)

    def test_add_local_file_is_not_a_file(self):
        """add_local_file() raise ValueError: expected file is a directory."""
        empty_dir = self.create_temporary_directory()

        with self.assertRaisesRegex(ValueError, f'"{empty_dir}" is not a file'):
            self.local_artifact.add_local_file(empty_dir)

    def test_add_local_file_relative_to_artifact_base_dir(self):
        """add_local_file() add relative file from an absolute directory."""
        artifact_base_dir = self.create_temporary_directory()
        filename = Path("README.txt")

        (file := artifact_base_dir / filename).write_bytes(b"")

        self.local_artifact.add_local_file(
            filename, artifact_base_dir=artifact_base_dir
        )

        self.assertEqual(self.local_artifact.files, {'README.txt': file})

    def test_add_local_file_artifact_raise_value_error_dir_is_relative(self):
        """add_local_file() raise ValueError if base_dir is relative."""
        directory = Path("does-not-exist")
        file = directory / "README.txt"
        with self.assertRaisesRegex(
            ValueError, f'"{directory}" must be absolute'
        ):
            self.local_artifact.add_local_file(
                file, artifact_base_dir=directory
            )

    def test_add_local_file_absolute_path_no_artifact_base_dir(self):
        """add_local_file() adds file. No artifact path or artifact_dir."""
        file = self.create_temporary_file()

        self.local_artifact.add_local_file(file)

        self.assertEqual(
            self.local_artifact.files,
            {file.name: file},
        )

    def test_add_local_file_duplicated_raise_value_error(self):
        """add_local_file() raise ValueError: file is already added."""
        file = self.create_temporary_file()
        self.local_artifact.add_local_file(file)

        with self.assertRaisesRegex(
            ValueError,
            rf"^File with the same path \({file.name}\) "
            rf'is already in the artifact \("{file}"\ and "{file}"\)',
        ):
            self.local_artifact.add_local_file(file)

    def test_serialize_for_create(self):
        """serialize_for_create_artifact return the expected dictionary."""
        workspace = "workspace"
        self.assertEqual(
            self.local_artifact.serialize_for_create_artifact(
                workspace=workspace
            ),
            {
                "category": self.category,
                "data": self.data,
                "files": self.files,
                "workspace": workspace,
                "work_request": None,
            },
        )

    def test_serialize_for_create_no_workspace(self):
        """serialize_for_create_artifact return dictionary without workspace."""
        self.assertNotIn(
            "workspace",
            self.local_artifact.serialize_for_create_artifact(workspace=None),
        )

    def test_validate_model_on_serialization(self):
        """serialize_for_create_artifact raise ValueError: invalid artifact."""
        file = self.create_temporary_file(suffix=".changes")
        artifact = BinaryUpload(files={file.name: file}, category="Test")

        # Remove the only file. The "artifact" object will not validate
        artifact.files.popitem()

        with self.assertRaisesRegex(ValueError, "^Model validation failed:"):
            artifact.serialize_for_create_artifact(workspace="System")

    def test_serialize_for_create_with_work_request(self):
        """serialize_for_create_artifact include the work_request."""
        workspace = "workspace"
        work_request = 5

        serialized = self.local_artifact.serialize_for_create_artifact(
            workspace=workspace, work_request=work_request
        )

        self.assertEqual(serialized["work_request"], work_request)

    def test_validate_files_length(self):
        """_validate_files_length return the files."""
        files = {"package1.deb": Path(), "package2.deb": Path()}
        self.assertEqual(
            LocalArtifact._validate_files_length(files, len(files)), files
        )

    def test_validate_files_length_raise_error(self):
        """_validate_files_length raise ValueError."""
        files = {}
        expected = 1
        with self.assertRaisesRegex(
            ValueError, f"Expected number of files: {expected} Actual: 0"
        ):
            LocalArtifact._validate_files_length(files, expected)


class PackageBuildLogTests(TestHelpersMixin, TestCase):
    """Tests for PackageBuildLog."""

    def setUp(self):
        """Set up for the tests."""
        self.artifact = PackageBuildLog(category="Debian")

        self.file = FileModel(
            size=10, checksums={"sha256": "hash"}, type="file"
        )

        self.directory = self.create_temporary_directory()

        self.build_filename = "log.build"
        self.build_file = self.directory / self.build_filename
        self.build_file.write_text("A line of log")

    def test_create(self):
        """create() method return the expected PackageBuildLog."""
        source = "hello"
        version = "2.10-2"

        artifact = PackageBuildLog.create(
            file=self.directory / "log.build",
            source=source,
            version=version,
        )

        expected_data = {
            "source": source,
            "version": version,
        }
        expected_files = {self.build_filename: self.build_file}

        expected = PackageBuildLog(
            category=PackageBuildLog._category,
            files=expected_files,
            data=expected_data,
        )
        self.assertEqual(artifact, expected)
        self.assertIsInstance(artifact, PackageBuildLog)

    def test_validate_files_must_be_one_raise(self):
        """Raise ValueError: unexpected number of files."""
        with self.assertRaisesRegex(
            ValueError, "^Expected number of files: 1 Actual: 0$"
        ):
            PackageBuildLog.validate_files_length_is_one({})

    def test_validate_files_number_success(self):
        """files_number_must_be_one() return files."""
        files = {"log.build": self.file}

        self.assertEqual(
            PackageBuildLog.validate_files_length_is_one(files),
            files,
        )

    def test_validate_file_ends_with_build(self):
        """File ends with .build: files_must_end_in_build return files."""
        files = {"log.build": self.file}

        self.assertEqual(PackageBuildLog.file_must_end_in_build(files), files)

    def test_validate_file_ends_with_build_raise_value_error(self):
        """Raise ValueError: file does not end in .build."""
        file = self.create_temporary_file(suffix=".txt")

        expected_message = (
            fr"""^Valid file suffixes: \['\.build'\]. """
            fr"""Invalid filename: "{file.name}"$"""
        )

        with self.assertRaisesRegex(ValueError, expected_message):
            PackageBuildLog.file_must_end_in_build({file.name: file})

    def test_json_serializable(self):
        """Artifact returned by create is JSON serializable."""
        artifact = PackageBuildLog.create(
            file=self.build_file, source="hello", version="2.10-2"
        )

        # No exception is raised
        json.dumps(
            artifact.serialize_for_create_artifact(workspace="some-workspace")
        )


class BinaryUploadTests(TestHelpersMixin, TestCase):
    """Tests for BinaryUpload."""

    def setUp(self):
        """Set up test."""
        self.workspace = "workspace"

        self.artifact = BinaryUpload(category=BinaryUpload._category)

        self.file = FileModel(
            size=10, checksums={"sha256": "hash"}, type="file"
        )

    def test_create(self):
        """create() return the correct object."""
        directory = self.create_temporary_directory()

        changes_filename = "python-network.changes"
        changes_file = directory / changes_filename

        # deb_file is not included in the BinaryUpload.files
        self.create_temporary_file(directory=directory)

        # output_file is included in the BinaryUpload.files
        output_file = self.create_temporary_file(directory=directory)
        changes = self.write_changes_file(changes_file, [output_file])

        artifact = BinaryUpload.create(
            changes_file=changes_file, exclude_files=set()
        )

        files = {changes_filename: changes_file, output_file.name: output_file}
        data = {
            "changes-fields": changes,
            "type": BinaryUpload._type,
        }

        expected = BinaryUpload(
            category=BinaryUpload._category,
            files=files,
            data=data,
        )

        self.assertEqual(artifact, expected)

    def test_create_skip_excluded_files(self):
        """BinaryUpload.create() does not add the excluded file."""
        changes_file = self.create_temporary_file(suffix=".changes")

        extra_file = self.create_temporary_file()

        self.write_changes_file(changes_file, files=[extra_file])

        binary_upload = BinaryUpload.create(
            changes_file=changes_file, exclude_files={extra_file}
        )

        files = {changes_file.name: changes_file}

        self.assertEqual(binary_upload.files, files)

    def test_create_no_files_in_changes(self):
        """BinaryUpload.create() return a package, .changes has no files."""
        changes_file = self.create_temporary_file(suffix=".changes")

        self.write_changes_file(changes_file, files=[])

        binary_upload = BinaryUpload.create(
            changes_file=changes_file, exclude_files=set()
        )

        files = {changes_file.name: changes_file}

        self.assertEqual(binary_upload.files, files)

    def test_type_must_be_in_data_raise(self):
        """type_must_be_in_data() raise ValueError."""
        with self.assertRaisesRegex(
            ValueError, '^Missing mandatory field in data: "type"$'
        ):
            BinaryUpload.type_must_be_in_data({})

    def test_type_must_be_in_data(self):
        """type_must_be_in_data() return the data."""
        data = {"type": "dpkg"}

        self.assertEqual(BinaryUpload.type_must_be_in_data(data), data)

    def test_json_serializable(self):
        """Artifact returned by create is JSON serializable."""
        directory = self.create_temporary_directory()
        output_file = self.create_temporary_file(directory=directory)
        changes = directory / "package.changes"
        self.write_changes_file(changes, files=[output_file])
        artifact = BinaryUpload.create(
            changes_file=changes, exclude_files=set()
        )

        json.dumps(
            artifact.serialize_for_create_artifact(workspace="some workspace")
        )

    def test_files_contain_changes_raise_value_error(self):
        """Raise ValueError: missing expected .changes file."""
        file = self.create_temporary_file()

        files = {file.name: file}

        expected_message = fr"No .changes in \['{file.name}'\]"
        with self.assertRaisesRegex(ValueError, expected_message):
            BinaryUpload.files_contain_changes(files)

    def test_files_contain_changes_return_files(self):
        """Return files: .changes found."""
        changes_file = self.create_temporary_file(suffix=".changes")

        self.write_changes_file(changes_file, files=[changes_file])

        files = {changes_file.name: changes_file}

        self.assertEqual(BinaryUpload.files_contain_changes(files), files)

    def test_file_contains_files_in_changes_return_files(self):
        """Return files: expected files match actual files."""
        buildlog_file = self.create_temporary_file()

        changes_file = self.create_temporary_file(suffix=".changes")

        self.write_changes_file(changes_file, files=[buildlog_file])

        files = {
            changes_file.name: changes_file,
            buildlog_file.name: buildlog_file,
        }

        self.assertEqual(
            BinaryUpload.files_contains_files_in_changes(files), files
        )

    def test_files_contains_files_in_changes_raise_error_extra_file(self):
        """BinaryUpload.files contain a file not listed in .changes file."""
        changes_file = self.create_temporary_file(suffix=".changes", prefix="a")

        some_file_1 = self.create_temporary_file(prefix="b")
        some_file_2 = self.create_temporary_file(prefix="c")

        self.write_changes_file(changes_file, files=[some_file_2])

        files = {some_file_1.name: some_file_1, changes_file.name: changes_file}

        files_str = f"'{changes_file.name}', '{some_file_1.name}'"

        message = (
            fr"Files in BinaryUpload must be in .changes "
            fr"\(excluding .changes\). Files: \[{files_str}\] "
            fr".changes: \['{some_file_2.name}'\]"
        )

        with self.assertRaisesRegex(ValueError, message):
            BinaryUpload.files_contains_files_in_changes(files)

    def test_file_contains_file_in_changes_make_loop_complete(self):
        """
        BinaryUpload.files does not contain .changes.

        This cannot happen during the normal execution:
        BinaryUpload.files_contain_changes would have failed.

        This test exist to make coverage 100% (making the
        "for file_name, file_path in files.items():" loop complete.
        """
        with self.assertRaises(AttributeError):
            BinaryUpload.files_contains_files_in_changes({})

    def test_file_contains_file_in_changes_no_files(self):
        """BinaryUpload.files contain only .changes with no extra files."""
        changes_file = self.create_temporary_file(suffix=".changes")

        self.write_changes_file(changes_file, files=[])

        files = {changes_file.name: changes_file}

        self.assertEqual(
            BinaryUpload.files_contains_files_in_changes(files), files
        )

    def test_files_contains_files_in_changes_no_files_but_file_packaged(self):
        """BinaryUpload.files .changes does not list any files, a file exist."""
        changes_file = self.create_temporary_file(suffix=".changes", prefix="a")

        self.write_changes_file(changes_file, files=[])

        file = self.create_temporary_file(prefix="b")

        files = {changes_file.name: changes_file, file.name: file}

        files_str = fr"'{changes_file.name}', '{file.name}'"

        message = (
            fr"Files in BinaryUpload must be in .changes "
            fr"\(excluding .changes\). "
            fr"Files: \[{files_str}\] .changes: \[\]"
        )
        with self.assertRaisesRegex(ValueError, message):
            BinaryUpload.files_contains_files_in_changes(files)

    def test_files_does_not_contain_file_in_changes(self):
        """
        BinaryUpload.files does not have a file referenced in .changes.

        Any file in BinaryUpload.files must be in changes (tested in other
        tests). But .changes might reference a file not attached in
        BinaryUpload.files. This is a common case: .changes contain
        the .deb files which are not in BinaryUpload but in a different
        artifact.

        BinaryUpload.files_contains_files_in_changes() must raise only
        if there is an attached file not referenced in .changes.
        """
        changes_file = self.create_temporary_file(suffix=".changes")

        deb_file = self.create_temporary_file(suffix=".deb")

        self.write_changes_file(changes_file, files=[deb_file])

        files = {changes_file.name: changes_file}

        self.assertEqual(
            BinaryUpload.files_contains_files_in_changes(files), files
        )


class Deb822DictToDictTests(TestCase):
    """Tests for deb822dict_to_dict function."""

    def assert_deb822dict_return_correct_value(self, value, expected):
        """Use deb822dict_to_dict(value) and check compare with expected."""
        actual = deb822dict_to_dict(value)

        self.assertEqual(actual, expected)
        json.dumps(actual)

    def test_dict(self):
        """Python dictionary is returned as it is."""
        to_convert = {"a": "b"}
        expected = {"a": "b"}
        self.assert_deb822dict_return_correct_value(to_convert, expected)

    def test_deb822_dict(self):
        """Deb822Dict is converted to a Python dict."""
        to_convert = deb822.Deb822Dict({"a": "b"})
        expected = {"a": "b"}
        self.assert_deb822dict_return_correct_value(to_convert, expected)

    def test_list(self):
        """A list with a Deb822Dict is returned as expected."""
        to_convert = ["key", deb822.Deb822Dict({"a": "b"})]
        expected = ["key", {"a": "b"}]
        self.assert_deb822dict_return_correct_value(to_convert, expected)

    def test_str(self):
        """A string is returned as it is."""
        to_convert = deb822dict_to_dict("all")
        expected = "all"
        self.assert_deb822dict_return_correct_value(to_convert, expected)


class BinaryPackagesTests(TestHelpersMixin, TestCase):
    """Tests for BinaryPackages."""

    def test_create(self):
        """create() return the expected package: correct data and files."""
        srcpkg_name = "hello"
        srcpkg_version = "2.10-2"
        version = "1.1.1"
        architecture = "amd64"
        packages = ["hello-traditional", "hello-dbg"]
        files = [
            self.create_temporary_file(
                prefix="debusine-artifact-test", suffix=".deb"
            ),
            self.create_temporary_file(
                prefix="debusine-artifact-test", suffix=".udeb"
            ),
        ]

        package = BinaryPackages.create(
            srcpkg_name=srcpkg_name,
            srcpkg_version=srcpkg_version,
            version=version,
            architecture=architecture,
            packages=packages,
            files=files,
        )

        expected = BinaryPackages(category=BinaryPackages._category)
        expected.data = {
            "srcpkg-name": srcpkg_name,
            "srcpkg-version": srcpkg_version,
            "version": version,
            "architecture": architecture,
            "packages": packages,
        }
        expected.files = {
            files[0].name: files[0],
            files[1].name: files[1],
        }

        self.assertEqual(package, expected)

    def test_files_must_end_in_deb_or_udeb(self):
        """files_must_end_in_deb_or_udeb() return the files."""
        files = {
            "hello_2.10-2_amd64.deb": None,
            "hello_2.10-2_amd64.udeb": None,
        }
        self.assertEqual(
            BinaryPackages.files_must_end_in_deb_or_udeb(files),
            files,
        )

    def test_files_must_end_in_deb_raise_value_error(self):
        """files_must_end_in_deb_or_udeb() raise ValueError."""
        filename = "README.txt"
        files = {filename: None}
        with self.assertRaisesRegex(
            ValueError,
            rf"^Valid file suffixes: \['.deb', '.udeb'\]. "
            rf"Invalid filename: \"{filename}\"$",
        ):
            BinaryPackages.files_must_end_in_deb_or_udeb(files)

    def test_files_more_than_zero(self):
        """files_more_than_zero() return the files."""
        files = {"hello.deb": None, "hello2.deb": None}

        self.assertEqual(BinaryPackages.files_more_than_zero(files), files)

    def test_files_more_than_zero_raise_value_error(self):
        """files_more_than_zero() raise ValueError: zero files."""
        with self.assertRaisesRegex(ValueError, "Must have at least one file"):
            BinaryPackages.files_more_than_zero({})

    def test_json_serializable(self):
        """Artifact returned by create is JSON serializable."""
        file = self.create_temporary_file(suffix=".deb")
        artifact = BinaryPackages.create(
            srcpkg_name="hello",
            srcpkg_version="2.10-2",
            version="2.10-2",
            architecture="amd64",
            packages=["hello_amd64.deb"],
            files=[file],
        )

        # This is to verity that serialize_for_create_artifact() is
        # not returning some object that might raise an exception on
        # json.dumps. E.g. if it returned (as a value of the dictionary) a set()
        json.dumps(
            artifact.serialize_for_create_artifact(workspace="some workspace")
        )


class WorkRequestDebugLogsTests(TestHelpersMixin, TestCase):
    """Tests for WorkRequestDebugLogs class."""

    def test_create(self):
        """Test create(): return instance with expected files and category."""
        log_file_1 = self.create_temporary_file()
        log_file_2 = self.create_temporary_file()
        package = WorkRequestDebugLogs.create(files=[log_file_1, log_file_2])

        expected = WorkRequestDebugLogs(category=WorkRequestDebugLogs._category)
        expected.files = {
            log_file_1.name: log_file_1,
            log_file_2.name: log_file_2,
        }

        self.assertEqual(package, expected)
