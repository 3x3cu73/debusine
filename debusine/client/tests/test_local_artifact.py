#  Copyright 2023 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.

"""Unit tests for classes in local_artifacts.py."""
import json
from pathlib import Path
from unittest import TestCase

import debian.deb822 as deb822

from debusine.client import utils
from debusine.client.local_artifact import (
    BinaryPackagesLocalArtifact,
    ChangesFileForBinaryUpload,
    LocalArtifact,
    PackageBuildLogLocalArtifact,
    PackageConfigForBuildLog,
    ValidationFailedLog,
    deb822dict_to_dict,
)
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

    def test_find_files_suffix(self):
        """find_files_suffix() return multiple files."""
        temporary_directory = self.create_temporary_directory()

        # Create two files to be returned
        (deb1_file := temporary_directory / "hello.deb").write_text("First")
        (deb2_file := temporary_directory / "hello-2.deb").write_text("Second")

        # Create a non-relevant file
        (temporary_directory / "README.txt").write_text("a test")

        # Create a file that could match (*.deb) but is a symbolic link
        (temporary_directory / "temp.deb").symlink_to(deb1_file)

        # Create a file that could match (*.deb) but is a directory
        (temporary_directory / "debian.deb").mkdir()

        self.assertEqual(
            utils.find_files_suffixes(temporary_directory, [".deb"]),
            sorted([deb1_file, deb2_file]),
        )

    def test_find_file_suffixes_one_file(self):
        """find_file_suffixes() return the expected file."""
        temporary_directory = self.create_temporary_directory()

        # Add a log file
        (log_file := temporary_directory / "log.build").write_text("log")

        # Add a file that is not returned
        (temporary_directory / "README.txt").write_text("README")

        # Check return the correct log file
        self.assertEqual(
            utils.find_file_suffixes(temporary_directory, [".build"]), log_file
        )

    def test_find_file_suffixes_multiple_files(self):
        """find_file_suffixes() return two files with different suffixes."""
        temporary_directory = self.create_temporary_directory()

        # Add a deb file
        (deb := temporary_directory / "file.deb").write_text("deb")

        # Add a udeb file
        (udeb := temporary_directory / "file.udeb").write_text("deb")

        # Add a file that is not returned
        (temporary_directory / "README.txt").write_text("README")

        # Check deb and udeb files
        self.assertEqual(
            utils.find_files_suffixes(temporary_directory, [".deb", ".udeb"]),
            sorted([deb, udeb]),
        )

    def test_find_file_suffix_raise_runtime_error(self):
        """find_file() raise RuntimeError: two possible log files."""
        temporary_directory = self.create_temporary_directory()

        suffix = "build"

        (file1 := temporary_directory / f"log1.{suffix}").write_text("Log1")
        (file2 := temporary_directory / f"log2.{suffix}").write_text("Log2")

        files = sorted([str(file1), str(file2)])

        # assertRaisesRegex must have the chars [] escaped
        files = str(files).replace("[", "").replace("]", "")

        suffix = ".build"

        with self.assertRaisesRegex(
            RuntimeError, rf"^More than one \['{suffix}'\] file: \[{files}\]$"
        ):
            utils.find_file_suffixes(temporary_directory, [suffix])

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

    def test_serialize_for_create_with_work_request(self):
        """serialize_for_create_artifact include the work_request."""
        workspace = "workspace"
        work_request = 5

        serialized = self.local_artifact.serialize_for_create_artifact(
            workspace=workspace, work_request=work_request
        )

        self.assertEqual(serialized["work_request"], work_request)


class PackageBuildLogLocalArtifactTests(TestHelpersMixin, TestCase):
    """Tests for PackageBuildLogLocalArtifact."""

    def setUp(self):
        """Set up for the tests."""
        self.artifact = PackageBuildLogLocalArtifact(category="Debian")

        self.file = FileModel(
            size=10, checksums={"sha256": "hash"}, type="file"
        )

        self.directory = self.create_temporary_directory()

        self.build_filename = "log.build"
        self.build_file = self.directory / self.build_filename
        self.build_file.write_text("A line of log")

    def test_create(self):
        """create() method return the expected PackageBuildLogLocalArtifact."""
        source = "hello"
        version = "2.10-2"

        artifact = PackageBuildLogLocalArtifact.create(
            file=self.directory / "log.build",
            source=source,
            version=version,
        )

        expected_data = {
            "source": source,
            "version": version,
        }
        expected_files = {self.build_filename: self.build_file}

        expected = PackageBuildLogLocalArtifact(
            category=PackageBuildLogLocalArtifact._category,
            files=expected_files,
            data=expected_data,
        )
        self.assertEqual(artifact, expected)
        self.assertIsInstance(artifact, PackageBuildLogLocalArtifact)

    def test_validate_files_must_be_one_raise(self):
        """Raise ValueError: unexpected number of files."""
        with self.assertRaisesRegex(
            ValueError, "^Expected number of files: 1 Actual: 0$"
        ):
            PackageBuildLogLocalArtifact.validate_files_length_is_one({})

    def test_validate_files_number_success(self):
        """files_number_must_be_one() return files."""
        files = {"log.build": self.file}

        self.assertEqual(
            PackageBuildLogLocalArtifact.validate_files_length_is_one(files),
            files,
        )

    def test_json_serializable(self):
        """Artifact returned by create is JSON serializable."""
        artifact = PackageBuildLogLocalArtifact.create(
            file=self.build_file, source="hello", version="2.10-2"
        )

        json.dumps(artifact.serialize_for_create_artifact(workspace="System"))


class ChangesFileForBinaryUploadTests(TestHelpersMixin, TestCase):
    """Tests for ChangesFileForBinaryUpload."""

    def setUp(self):
        """Set up test."""
        self.workspace = "workspace"

        self.artifact = ChangesFileForBinaryUpload(
            category=ChangesFileForBinaryUpload._category
        )

        self.file = FileModel(
            size=10, checksums={"sha256": "hash"}, type="file"
        )

    def test_create(self):
        """create() return the correct object."""
        directory = self.create_temporary_directory()

        changes_filename = "python-network.changes"
        changes_file = directory / changes_filename
        changes = self.write_changes_file(changes_file, [])

        artifact = ChangesFileForBinaryUpload.create(file=changes_file)

        files = {changes_filename: changes_file}
        data = {
            "changes-fields": changes,
            "type": ChangesFileForBinaryUpload._type,
        }

        expected = ChangesFileForBinaryUpload(
            category=ChangesFileForBinaryUpload._category,
            files=files,
            data=data,
        )

        self.assertEqual(artifact, expected)

    def test_validate_files_must_be_one_raise(self):
        """Raise ValueError: unexpected number of files."""
        with self.assertRaisesRegex(
            ValueError, "^Expected number of files: 1 Actual: 0$"
        ):
            ChangesFileForBinaryUpload.files_number_must_be_one({})

    def test_validate_files_number_success(self):
        """files_number_must_be_one() return files."""
        files = {"python-network.changes": self.file}

        self.assertEqual(
            ChangesFileForBinaryUpload.files_number_must_be_one(files),
            files,
        )

    def test_type_must_be_in_data_raise(self):
        """type_must_be_in_data() raise ValueError."""
        with self.assertRaisesRegex(
            ValueError, '^Missing mandatory field in data: "type"$'
        ):
            ChangesFileForBinaryUpload.type_must_be_in_data({})

    def test_type_must_be_in_data(self):
        """type_must_be_in_data() return the data."""
        data = {"type": "dpkg"}

        self.assertEqual(
            ChangesFileForBinaryUpload.type_must_be_in_data(data), data
        )

    def test_file_must_end_in_changes_raise(self):
        """file_must_end_in_changes() raise ValueError."""
        filename = "a.log"

        files = {filename: self.file}

        with self.assertRaisesRegex(
            ValueError,
            rf"^Valid file suffixes: \['.changes'\]. "
            f'Invalid filename: "{filename}"$',
        ):
            ChangesFileForBinaryUpload.file_must_end_in_changes(files)

    def test_file_must_end_in_changes(self):
        """file_must_end_in_changes() return the files."""
        files = {"python-network.changes": self.file}

        self.assertEqual(
            ChangesFileForBinaryUpload.file_must_end_in_changes(files),
            files,
        )

    def test_json_serializable(self):
        """Artifact returned by create is JSON serializable."""
        file = self.create_temporary_file(prefix="debusine-tests")
        artifact = ChangesFileForBinaryUpload.create(file=file)

        json.dumps(artifact.serialize_for_create_artifact(workspace="System"))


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


class BinaryPackagesLocalArtifactTests(TestHelpersMixin, TestCase):
    """Tests for BinaryPackagesLocalArtifact."""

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

        package = BinaryPackagesLocalArtifact.create(
            srcpkg_name=srcpkg_name,
            srcpkg_version=srcpkg_version,
            version=version,
            architecture=architecture,
            packages=packages,
            files=files,
        )

        expected = BinaryPackagesLocalArtifact(
            category=BinaryPackagesLocalArtifact._category
        )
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
            BinaryPackagesLocalArtifact.files_must_end_in_deb_or_udeb(files),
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
            BinaryPackagesLocalArtifact.files_must_end_in_deb_or_udeb(files)

    def test_files_more_than_zero(self):
        """files_more_than_zero() return the files."""
        files = {"hello.deb": None, "hello2.deb": None}

        self.assertEqual(
            BinaryPackagesLocalArtifact.files_more_than_zero(files), files
        )

    def test_files_more_than_zero_raise_value_error(self):
        """files_more_than_zero() raise ValueError: zero files."""
        with self.assertRaisesRegex(ValueError, "Must have at least one file"):
            BinaryPackagesLocalArtifact.files_more_than_zero({})

    def test_json_serializable(self):
        """Artifact returned by create is JSON serializable."""
        file = self.create_temporary_file(prefix="debusine-tests")
        artifact = BinaryPackagesLocalArtifact.create(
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
        json.dumps(artifact.serialize_for_create_artifact(workspace="System"))


class PackageConfigForBuildLogTests(TestHelpersMixin, TestCase):
    """Tests for PackageConfigForBuildLog class."""

    def test_create(self):
        """Test create()."""
        log_file = self.create_temporary_file()
        package = PackageConfigForBuildLog.create(file=log_file)

        expected = PackageConfigForBuildLog(
            category=PackageConfigForBuildLog._category
        )
        expected.files = {log_file.name: log_file}

        self.assertEqual(package, expected)


class ValidationFailedLogTests(TestHelpersMixin, TestCase):
    """Tests for PackageConfigForBuildLog class."""

    def test_create(self):
        """Test create()."""
        log_file = self.create_temporary_file()
        package = ValidationFailedLog.create(file=log_file)

        expected = ValidationFailedLog(category=ValidationFailedLog._category)
        expected.files = {log_file.name: log_file}

        self.assertEqual(package, expected)
