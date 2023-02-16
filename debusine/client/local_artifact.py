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
from typing import Optional

import debian.deb822 as deb822

import pydantic
from pydantic import BaseModel

from debusine.client.models import ArtifactCreateRequest, FileModel, FilesType


class LocalArtifact(BaseModel):
    """Represent an artifact locally."""

    category: str

    # Keys are paths in the artifact. Values the paths in the local system
    files: dict[str, Path] = {}
    data: dict = {}

    def add_local_file(
        self,
        local_path: Path,
        *,
        artifact_path: Optional[Path] = None,
        artifact_dir: Optional[Path] = None,
    ):
        """
        Add a local file in the artifact.

        :param local_path: file in the local file system that is added
           to the artifact
        :param artifact_path: path including the filename
        :param artifact_dir: the file is added in artifact_dir / filename

        If artifact_path and artifact_dir are None: the file is added
        in the root of the artifact with its filename.
        """
        if artifact_path is not None and artifact_dir is not None:
            raise ValueError(
                "artifact_path and artifact_dir cannot be same at the same time"
            )

        if str(artifact_path).endswith("/"):
            raise ValueError(f"artifact_path ({artifact_path}) cannot end in /")

        if artifact_dir is not None:
            artifact_path = str(artifact_dir / local_path.name)

        if artifact_dir is None and artifact_path is None:
            artifact_path = local_path.name

        artifact_path = str(artifact_path).lstrip("/")

        if artifact_path in self.files:
            raise ValueError(
                f"File with the same path ({artifact_path}) "
                f"is already in the artifact"
            )

        self.files[artifact_path] = local_path

    @staticmethod
    def find_file_suffix(directory: Path, suffix: str) -> Optional[Path]:
        """
        Find and return file ending with suffix in directory.

        Finds regular files (no symbolic links, directories, etc.).

        Raise RuntimeError if more than one file could be returned.
        """
        found_file = None

        for file in sorted(directory.iterdir()):
            if file.is_symlink():
                continue

            if not file.is_file():
                continue

            if file.suffix == suffix:
                if found_file is not None:
                    raise RuntimeError(
                        f'More than one {suffix} file: "{found_file}", "{file}"'
                    )

                found_file = file

        return found_file

    def serialize_for_create_artifact(self, *, workspace: str) -> dict:
        """Return dictionary to be used by the API to create an artifact."""
        files: [str, FileModel] = {}
        for artifact_path, local_path in self.files.items():
            files[artifact_path] = FileModel.create_from(local_path)

        return ArtifactCreateRequest(
            workspace=workspace,
            category=self.category,
            files=files,
            data=self.data,
        ).dict()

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
        cls, files: FilesType, suffix: str
    ) -> FilesType:  # noqa: U100
        """Raise ValueError if file does not end in suffix."""
        for file_name in files.keys():
            if not file_name.endswith(suffix):
                raise ValueError(
                    f'File suffix must be "{suffix}". '
                    f'Current filename: "{file_name}"'
                )
        return files


class PackageBuildLogLocalArtifact(LocalArtifact):
    """PackageBuildLogLocalArtifact methods."""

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
        package = PackageBuildLogLocalArtifact(category=cls._category)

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
    """ChangesFileForBinaryUpload methods."""

    _category = "binary-upload"
    _type = "dpkg-buildpackage"

    @classmethod
    def create(
        cls,
        *,
        file: Path,
    ) -> "ChangesFileForBinaryUpload":
        """Return a PackageBuildLogLocalArtifact."""
        package = ChangesFileForBinaryUpload(category=cls._category)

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
        return super()._validate_files_end_in(files, ".changes")
