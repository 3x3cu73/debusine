# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""
Local artifact's representation.

See docs/design/ontology.html for the semantics of the Artifacts.
"""
from pathlib import Path
from typing import Any, Optional, Sequence

import debian.deb822 as deb822

import pydantic

from debusine.client.models import (
    ArtifactCreateRequest,
    FileModel,
    FilesType,
    StrictBaseModel,
)


class LocalArtifact(StrictBaseModel):
    """Represent an artifact locally."""

    category: str

    # Keys are paths in the artifact. Values the paths in the local system
    files: dict[str, Path] = {}
    data: dict = {}

    @classmethod
    def _create(cls) -> Any:
        # Python 3.11: use typing.Self instead of Any
        return cls(category=cls._category)

    def add_local_file(
        self,
        file: Path,
        *,
        artifact_base_dir: Optional[Path] = None,
    ):
        """
        Add a local file in the artifact.

        :param file: file in the local file system that is added
           to the artifact
        :param artifact_base_dir: base directory of the artifact. Must be
           an absolute path.
           If it's None: file is added in the root of the artifact.
           If it's not None: file is added with the relative path of the
           file with the artifact_base_dir. E.g.
           file=/tmp/artifact/dir1/file1
           artifact_base_dir=/tmp/artifact
           Path of this file in the artifact: dir1/file1
        :raises ValueError: artifact_base_dir is not absolute or is not
          a directory; file does not exist; the path in the artifact already
          had a file.
        """
        if artifact_base_dir is not None:
            if not artifact_base_dir.is_absolute():
                raise ValueError(f'"{artifact_base_dir}" must be absolute')
            if not artifact_base_dir.is_dir():
                raise ValueError(
                    f'"{artifact_base_dir}" does not exist or '
                    f'is not a directory'
                )

            if not file.is_absolute():
                file = artifact_base_dir.joinpath(file)

            path_in_artifact = file.relative_to(artifact_base_dir).as_posix()
        else:
            path_in_artifact = file.name

        if not file.exists():
            raise ValueError(f'"{file}" does not exist')

        if not file.is_file():
            raise ValueError(f'"{file}" is not a file')

        file_absolute = file.absolute()

        if path_in_artifact in self.files:
            raise ValueError(
                f"File with the same path ({path_in_artifact}) "
                f"is already in the artifact "
                f'("{self.files[path_in_artifact]}" and "{file_absolute}")'
            )

        self.files[path_in_artifact] = file_absolute

    def serialize_for_create_artifact(
        self, *, workspace: Optional[str], work_request: Optional[int] = None
    ) -> dict:
        """Return dictionary to be used by the API to create an artifact."""
        files: [str, FileModel] = {}
        for artifact_path, local_path in self.files.items():
            files[artifact_path] = FileModel.create_from(local_path)

        serialized = ArtifactCreateRequest(
            workspace=workspace,
            category=self.category,
            files=files,
            data=self.data,
            work_request=work_request,
        ).dict()

        # If the workspace was not specified: do not send it to the API.
        # The server will assign it.
        if serialized["workspace"] is None:
            del serialized["workspace"]

        return serialized

    @classmethod
    def _validate_files_length(
        cls, files: FilesType, number_of_files: int
    ) -> FilesType:  # noqa: U100
        """Raise ValueError if number of files is not 1."""
        if (actual_number_files := len(files)) != 1:
            raise ValueError(
                f"Expected number of files: {number_of_files} "
                f"Actual: {actual_number_files}"
            )
        return files

    @classmethod
    def _validate_files_end_in(
        cls, files: FilesType, suffixes: Sequence[str]
    ) -> FilesType:  # noqa: U100
        """Raise ValueError if any file does not end in one of suffixes."""
        for file_name in files.keys():
            if not file_name.endswith(tuple(suffixes)):
                raise ValueError(
                    f'Valid file suffixes: {suffixes}. '
                    f'Invalid filename: "{file_name}"'
                )
        return files


class PackageConfigForBuildLog(LocalArtifact):
    """PackageConfigLog: represents a debusine config for build log file."""

    _category = "config-for-build-log"

    category: str

    @classmethod
    def create(cls, *, file: Path) -> "PackageConfigForBuildLog":
        """Return a PackageConfigForBuildLog."""
        package = super()._create()

        package.add_local_file(file)

        return package


class PackageBuildLogLocalArtifact(LocalArtifact):
    """PackageBuildLogLocalArtifact: represents a build log file."""

    _category = "build-log"

    @classmethod
    def create(
        cls,
        *,
        file: Path,
        source: str,
        version: str,
    ) -> "PackageBuildLogLocalArtifact":
        """Return a PackageBuildLogLocalArtifact."""
        package = super()._create()

        package.add_local_file(file)

        package.data["source"] = source
        package.data["version"] = version

        return package

    @pydantic.validator("files")
    def validate_files_length_is_one(
        cls, files: FilesType  # noqa: U100
    ) -> FilesType:
        """Validate that artifact has only one file."""
        return super()._validate_files_length(files, 1)


def deb822dict_to_dict(element):
    """
    Traverse recursively element converting Deb822Dict to dict.

    deb822.Changes() return a Deb822Dict with some other inner-elements
    being Deb822Dict. This function traverse it and converts any elements
    being a Deb822Dict to a Python dict.

    Reason is to simplify is that json module cannot encode Deb822Dict. To
    simplify let's convert Deb822Dict as soon as possible to dict.
    """
    if isinstance(element, (dict, deb822.Deb822Dict)):
        result = {}
        for key, value in element.items():
            result[key] = deb822dict_to_dict(value)
    elif isinstance(element, list):
        result = []
        for item in element:
            result.append(deb822dict_to_dict(item))
    else:
        result = element

    return result


class ChangesFileForBinaryUpload(LocalArtifact):
    """ChangesFileForBinaryUpload: encapsulates a .changes file."""

    _category = "binary-upload"
    _type = "dpkg-buildpackage"

    @classmethod
    def create(
        cls,
        *,
        file: Path,
    ) -> "ChangesFileForBinaryUpload":
        """
        Return a PackageBuildLogLocalArtifact.

        :param file: a .changes file. Parsed by deb822.Changes.
        """
        package = super()._create()

        package.add_local_file(file)

        package.data["type"] = cls._type

        with open(file) as changes_file:
            package.data["changes-fields"] = deb822dict_to_dict(
                deb822.Changes(changes_file)
            )

        return package

    @pydantic.validator("data")
    def type_must_be_in_data(cls, data):  # noqa: U100
        """Raise ValueError if no 'type' in data."""
        if "type" not in data:
            raise ValueError('Missing mandatory field in data: "type"')

        return data

    @pydantic.validator("files")
    def files_number_must_be_one(
        cls, files: FilesType  # noqa: U100
    ) -> FilesType:
        """Raise ValueError if the number of files is not one."""
        return super()._validate_files_length(files, 1)

    @pydantic.validator("files")
    def file_must_end_in_changes(
        cls, files: FilesType  # noqa: U100
    ) -> FilesType:
        """Raise ValueError if file has the wrong extension."""
        return super()._validate_files_end_in(files, [".changes"])


class BinaryPackagesLocalArtifact(LocalArtifact):
    r"""BinaryPackagesLocalArtifact: encapsulates \*.deb / \*.udeb."""

    _category = "debian:binary-packages"

    @classmethod
    def create(
        cls,
        *,
        srcpkg_name: str,
        srcpkg_version: str,
        version: str,
        architecture: str,
        packages: list[str],
        files: list[Path],
    ) -> "BinaryPackagesLocalArtifact":
        """Return a BinaryPackagesLocalArtifact setting files and data."""
        package = super()._create()

        package.data = {
            "srcpkg-name": srcpkg_name,
            "srcpkg-version": srcpkg_version,
            "version": version,
            "architecture": architecture,
            "packages": packages,  # binary packages part of the
            # build for architecture
        }

        for file in files:
            package.add_local_file(file)

        return package

    @pydantic.validator("files")
    def files_must_end_in_deb_or_udeb(
        cls, files: FilesType  # noqa: U100
    ) -> FilesType:
        """Raise ValueError if a file does not end in .deb or .udeb."""
        return super()._validate_files_end_in(files, [".deb", ".udeb"])

    @pydantic.validator("files")
    def files_more_than_zero(cls, files: FilesType) -> FilesType:  # noqa: U100
        """Raise ValueError if len(files) == 0."""
        if len(files) == 0:
            raise ValueError("Must have at least one file")

        return files


class ValidationFailedLog(LocalArtifact):
    """ValidationFailed: add logs of a failed validation."""

    _category = "validation-failed-log"

    category: str

    @classmethod
    def create(cls, *, file: Path) -> "ValidationFailedLog":
        """Return a ValidationFailedLog."""
        package = super()._create()

        package.add_local_file(file)

        return package
