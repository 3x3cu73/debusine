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
import json
import re
from collections.abc import Iterable, Sequence
from datetime import datetime
from json import JSONDecodeError
from pathlib import Path
from typing import Any, Optional, Union

from debian import deb822, debfile

try:
    import pydantic.v1 as pydantic
except ImportError:
    import pydantic  # type: ignore

import debusine.artifacts.models as data_models
from debusine import utils
from debusine.artifacts.utils import files_in_meta_file_match_files
from debusine.client.models import (
    ArtifactCreateRequest,
    FileRequest,
    FilesRequestType,
    StrictBaseModel,
    model_to_json_serializable_dict,
)


class LocalArtifact(StrictBaseModel):
    """Represent an artifact locally."""

    category: str

    # Keys are paths in the artifact. Values the paths in the local system
    files: dict[str, Path] = pydantic.Field(default_factory=dict)
    data: Union[dict[str, Any], data_models.ArtifactData] = pydantic.Field(
        default_factory=dict
    )

    _local_artifacts_category_to_class: dict[str, type["LocalArtifact"]] = {}

    def __init_subclass__(cls, **kwargs):
        """
        Register subclass into LocalArtifact._local_artifacts_category_to_class.

        Allow to list possible valid options (in the client or server).
        """
        super().__init_subclass__(**kwargs)

        LocalArtifact._local_artifacts_category_to_class[cls._category] = cls

    @staticmethod
    def artifact_categories() -> list[str]:
        """Return list of artifact categories."""
        return list(LocalArtifact._local_artifacts_category_to_class.keys())

    @pydantic.validator("category")
    def _validate_category(cls, category: str) -> str:
        """Validate that the category is known."""
        if category not in cls._local_artifacts_category_to_class:
            raise ValueError(
                f"Invalid category: '{category}'. Expected one of "
                f"{', '.join(sorted(cls._local_artifacts_category_to_class))}."
            )
        return category

    @staticmethod
    def class_from_category(category: str) -> type["LocalArtifact"]:
        """Return class sub_local_artifact."""
        return LocalArtifact._local_artifacts_category_to_class[category]

    def add_local_file(
        self,
        file: Path,
        *,
        artifact_base_dir: Optional[Path] = None,
        override_name: Optional[str] = None,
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
        :param override_name: if not None: use it instead of file.name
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

        if override_name is not None:
            path_in_artifact = override_name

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

    def validate_model(self):
        """Raise ValueError with an error if the model is not valid."""
        *_, error = pydantic.validate_model(self.__class__, self.__dict__)

        if error is not None:
            raise ValueError(f"Model validation failed: {error}")

    def serialize_for_create_artifact(
        self,
        *,
        workspace: Optional[str],
        work_request: Optional[int] = None,
        expire_at: Optional[datetime] = None,
    ) -> dict[str, Any]:
        """Return dictionary to be used by the API to create an artifact."""
        files: FilesRequestType = FilesRequestType({})
        for artifact_path, local_path in self.files.items():
            files[artifact_path] = FileRequest.create_from(local_path)

        self.validate_model()

        serialized = model_to_json_serializable_dict(
            ArtifactCreateRequest(
                workspace=workspace,
                category=self.category,
                files=files,
                data=(
                    self.data.dict()
                    if isinstance(self.data, data_models.ArtifactData)
                    else self.data
                ),
                work_request=work_request,
                expire_at=expire_at,
            )
        )

        # If the workspace was not specified: do not send it to the API.
        # The server will assign it.
        if serialized["workspace"] is None:
            del serialized["workspace"]

        return serialized

    @classmethod
    def _validate_files_length(
        cls, files: dict[str, Path], number_of_files: int
    ) -> dict[str, Path]:  # noqa: U100
        """Raise ValueError if number of files is not number_of_files."""
        if (actual_number_files := len(files)) != number_of_files:
            raise ValueError(
                f"Expected number of files: {number_of_files} "
                f"Actual: {actual_number_files}"
            )
        return files

    @classmethod
    def _validate_files_end_in(
        cls, files: dict[str, Path], suffixes: Sequence[str]
    ) -> dict[str, Path]:  # noqa: U100
        """Raise ValueError if any file does not end in one of suffixes."""
        for file_name in files.keys():
            if not file_name.endswith(tuple(suffixes)):
                raise ValueError(
                    f'Valid file suffixes: {suffixes}. '
                    f'Invalid filename: "{file_name}"'
                )
        return files

    @classmethod
    def _validate_exactly_one_file_ends_in(
        cls, files: dict[str, Path], suffix: str
    ) -> dict[str, Path]:  # noqa: U100
        """Raise ValueError if files doesn't have exactly 1 file with suffix."""
        changes_files = sum(1 for file in files if file.endswith(suffix))
        if changes_files != 1:
            raise ValueError(
                f"Expecting 1 {suffix} file in {sorted(files.keys())}"
            )
        return files


class WorkRequestDebugLogs(LocalArtifact):
    """
    WorkRequestDebugLogs: help debugging issues executing the task.

    Log files for debusine users in order to debug possible problems in their
    WorkRequests.
    """

    _category = "debusine:work-request-debug-logs"
    data: data_models.EmptyArtifactData = pydantic.Field(
        default_factory=data_models.EmptyArtifactData
    )

    @classmethod
    def create(cls, *, files: Iterable[Path]) -> "WorkRequestDebugLogs":
        """Return a WorkRequestDebugLogs."""
        artifact = WorkRequestDebugLogs(category=cls._category)

        for file in files:
            artifact.add_local_file(file)

        return artifact


class PackageBuildLog(LocalArtifact):
    """PackageBuildLog: represents a build log file."""

    _category = "debian:package-build-log"
    data: data_models.DebianPackageBuildLog

    @classmethod
    def create(
        cls,
        *,
        file: Path,
        source: str,
        version: str,
    ) -> "PackageBuildLog":
        """Return a PackageBuildLog."""
        artifact = cls(
            category=cls._category,
            data=data_models.DebianPackageBuildLog(
                source=source, version=version, filename=file.name
            ),
        )

        artifact.add_local_file(file)

        return artifact

    @pydantic.validator("files")
    def validate_files_length_is_one(
        cls, files: dict[str, Path]  # noqa: U100
    ) -> dict[str, Path]:
        """Validate that artifact has only one file."""
        return super()._validate_files_length(files, 1)

    @pydantic.validator("files")
    def file_must_end_in_build(
        cls, files: dict[str, Path]  # noqa: U100
    ) -> dict[str, Path]:
        """Raise ValueError if the file does not end in .build."""
        return super()._validate_files_end_in(files, [".build"])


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


class Upload(LocalArtifact):
    """Upload: encapsulate a .changes and files listed in it."""

    _category = "debian:upload"
    _type = "dpkg"

    @classmethod
    def create(
        cls,
        *,
        changes_file: Path,
        exclude_files: Union[frozenset[Path], set[Path]] = frozenset(),
    ) -> "Upload":
        """
        Return a Upload. Add the changes_files and files listed in it.

        :param changes_file: a .changes file. Parsed by deb822.Changes.
        :param exclude_files: do not add them in files even if listed in the
          Files section in the changes_file.
        """
        with changes_file.open() as changes_obj:
            data = {
                "type": cls._type,
                "changes_fields": deb822dict_to_dict(
                    deb822.Changes(changes_obj)
                ),
            }

        artifact = cls(category=cls._category, data=data)

        artifact.add_local_file(changes_file)

        # Add any files referenced by .changes (excluding the exclude_files)
        base_directory = changes_file.parent
        for file in data["changes_fields"].get("Files", []):
            file = base_directory / file["name"]

            if file not in exclude_files:
                artifact.add_local_file(file)

        return artifact

    @classmethod
    def _changes_architectures(
        cls, data: dict[str, Any]
    ) -> frozenset[str]:  # noqa: U100
        return frozenset(data["changes_fields"]["Architecture"].split())

    @classmethod
    def _changes_filenames(
        cls, data: dict[str, Any]
    ) -> list[str]:  # noqa: U100
        return [file["name"] for file in data["changes_fields"]["Files"]]

    @pydantic.validator("data")
    def type_must_be_in_data(cls, data):  # noqa: U100
        """Raise ValueError if no 'type' in data."""
        if "type" not in data:
            raise ValueError('Missing mandatory field in data: "type"')

        return data

    @pydantic.validator("data")
    def metadata_contains_debs_if_binary(cls, data: dict[str, Any]):
        """
        Validate that binary uploads reference binaries.

        And that source uploads don't contain any.
        """
        archs = cls._changes_architectures(data)

        filenames = cls._changes_filenames(data)
        binaries = [
            file for file in filenames if file.endswith((".deb", ".udeb"))
        ]

        if archs == frozenset({"source"}) and binaries:
            raise ValueError(
                f"Unexpected binary packages {binaries} found in source-only "
                f"upload."
            )
        elif archs - frozenset({"source"}) and not binaries:
            raise ValueError(
                f"No .debs found in {sorted(filenames)} which is expected to "
                f"contain binaries for {', '.join(archs)}"
            )
        return data

    @pydantic.validator("data")
    def metadata_contains_dsc_if_source(cls, data: dict[str, Any]):
        """
        Validate that source uploads contain one and only one source package.

        And that binary-only uploads don't contain any.
        """
        archs = cls._changes_architectures(data)

        filenames = cls._changes_filenames(data)
        sources = [file for file in filenames if file.endswith(".dsc")]
        archs = cls._changes_architectures(data)

        if "source" in archs and len(sources) != 1:
            raise ValueError(
                f"Expected to find one and only one source package in source "
                f"upload. Found {sources}."
            )
        elif "source" not in archs and sources:
            raise ValueError(
                f"Binary uploads cannot contain source packages. "
                f"Found: {sources}."
            )
        return data

    @pydantic.validator("files")
    def files_contain_changes(cls, files: dict[str, Path]):
        """Raise ValueError when files does not have exactly 1 .changes file."""
        return cls._validate_exactly_one_file_ends_in(files, ".changes")

    @pydantic.validator("files")
    def files_contains_files_in_changes(
        cls, files: dict[str, Path]  # noqa: U100
    ):
        """
        Validate that set(files) == set(files_in_changes_file).

        Exception: The .changes file must be in files but not in the .changes
        file.
        """
        return files_in_meta_file_match_files(
            ".changes",
            deb822.Changes,
            files,
        )


class SourcePackage(LocalArtifact):
    """SourcePackage: contains source code to be built into BinaryPackages."""

    _category = "debian:source-package"

    data: data_models.DebianSourcePackage

    @classmethod
    def create(
        cls, *, name: str, version: str, files: list[Path]
    ) -> "SourcePackage":
        """Return a SourcePackage setting files and data."""
        dsc_fields = {}
        for file in files:
            if file.suffix == ".dsc":
                dsc_fields = deb822dict_to_dict(utils.read_dsc(file))

        data = data_models.DebianSourcePackage(
            name=name,
            version=version,
            type="dpkg",
            dsc_fields=dsc_fields,
        )

        artifact = cls(category=cls._category, data=data)

        for file in files:
            artifact.add_local_file(file)

        return artifact

    @pydantic.validator("files")
    def files_contain_one_dsc(cls, files: dict[str, Path]):
        """Raise ValueError when files does not have exactly 1 .dsc file."""
        return cls._validate_exactly_one_file_ends_in(files, ".dsc")

    @pydantic.validator("files")
    def files_contains_files_in_dsc(cls, files: dict[str, Path]):  # noqa: U100
        """
        Validate that set(files) == set(files_in_dsc_file).

        Exception: The .dsc file must be in files but not in the .dsc file.
        """
        return files_in_meta_file_match_files(".dsc", deb822.Dsc, files)


class BinaryPackage(LocalArtifact):
    r"""BinaryPackage: encapsulates a single \*.deb / \*.udeb."""

    _category = "debian:binary-package"

    data: data_models.DebianBinaryPackage

    @classmethod
    def create(cls, *, file: Path) -> "BinaryPackage":
        """Return a BinaryPackage setting file and data."""
        pkg = debfile.DebFile(file)
        try:
            control = pkg.control.debcontrol()
            control_files = sorted(
                name.lstrip("./")
                for name in pkg.control
                if name.startswith("./")
            )
        finally:
            pkg.close()
        srcpkg_name = control.get("Source", control["Package"])
        if (m := re.match(r"^(.*) \((.*)\)$", srcpkg_name)) is not None:
            srcpkg_name, srcpkg_version = m.groups()
        else:
            srcpkg_version = control["Version"]
        data = data_models.DebianBinaryPackage(
            srcpkg_name=srcpkg_name,
            srcpkg_version=srcpkg_version,
            deb_fields=deb822dict_to_dict(control),
            deb_control_files=control_files,
        )

        artifact = cls(category=cls._category, data=data)

        artifact.add_local_file(file)

        return artifact

    @pydantic.validator("files")
    def files_must_end_in_deb_or_udeb(
        cls, files: dict[str, Path]  # noqa: U100
    ) -> dict[str, Path]:
        """Raise ValueError if a file does not end in .deb or .udeb."""
        return super()._validate_files_end_in(files, [".deb", ".udeb"])

    @pydantic.validator("files")
    def files_exactly_one(
        cls, files: dict[str, Path]  # noqa: U100
    ) -> dict[str, Path]:
        """Raise ValueError if len(files) != 1."""
        if len(files) != 1:
            raise ValueError("Must have exactly one file")

        return files


class BinaryPackages(LocalArtifact):
    r"""BinaryPackages: encapsulates a group of \*.deb / \*.udeb."""

    _category = "debian:binary-packages"

    data: data_models.DebianBinaryPackages

    @classmethod
    def create(
        cls,
        *,
        srcpkg_name: str,
        srcpkg_version: str,
        version: str,
        architecture: str,
        files: list[Path],
    ) -> "BinaryPackages":
        """Return a BinaryPackages setting files and data."""
        data = data_models.DebianBinaryPackages(
            srcpkg_name=srcpkg_name,
            srcpkg_version=srcpkg_version,
            version=version,
            architecture=architecture,
            # It might be better to get this from the metadata in the
            # package, but that would be rather more effort and isn't
            # currently vital.
            packages=[path.name.split("_", 1)[0] for path in files],
        )

        artifact = cls(category=cls._category, data=data)

        for file in files:
            artifact.add_local_file(file)

        return artifact

    @pydantic.validator("files")
    def files_must_end_in_deb_or_udeb(
        cls, files: dict[str, Path]  # noqa: U100
    ) -> dict[str, Path]:
        """Raise ValueError if a file does not end in .deb or .udeb."""
        return super()._validate_files_end_in(files, [".deb", ".udeb"])

    @pydantic.validator("files")
    def files_more_than_zero(
        cls, files: dict[str, Path]  # noqa: U100
    ) -> dict[str, Path]:
        """Raise ValueError if len(files) == 0."""
        if len(files) == 0:
            raise ValueError("Must have at least one file")

        return files


class LintianArtifact(LocalArtifact):
    """LintianArtifact: encapsulate result of the Lintian run."""

    _category = "debian:lintian"

    data: data_models.DebianLintian

    @classmethod
    def create(
        cls, analysis: Path, lintian_output: Path, summary: dict[str, Any]
    ) -> "LintianArtifact":
        """Return a LintianArtifact with the files set."""
        data = data_models.DebianLintian(summary=summary)

        artifact = cls(category=cls._category, data=data)

        artifact.add_local_file(analysis, override_name="analysis.json")
        artifact.add_local_file(lintian_output, override_name="lintian.txt")

        return artifact

    @pydantic.validator("files")
    def _validate_required_files(
        cls, files: dict[str, Path]  # noqa: U100
    ) -> dict[str, Path]:
        """Artifact contain "analysis.json, "lintian.txt"."""
        # The .create() method already enforces having the correct files
        # But the artifact can be created using debusine.client or a web form,
        # which do not use the .create() of LintianArtifact but the
        # LocalArtifact. That's the reason that is needed to validate
        # that the required files are attached
        required_files = {"analysis.json", "lintian.txt"}
        if files.keys() != required_files:
            raise ValueError(f"Files required: {sorted(required_files)}")

        return files

    @staticmethod
    def _file_is_json_or_raise_value_error(
        file_name: str, files: dict[str, Path]
    ) -> None:
        """Raise ValueError() if file_name in files is not valid JSON."""
        with files[file_name].open() as file:
            try:
                json.load(file)
            except JSONDecodeError as exc:
                raise ValueError(f"{file_name} is not valid JSON: {exc}")

    @pydantic.validator("files")
    def _validate_file_analysis_is_json(
        cls, files: dict[str, Path]  # noqa: U100
    ) -> dict[str, Path]:
        """Validate that "analysis.json" is valid JSON."""
        cls._file_is_json_or_raise_value_error("analysis.json", files)
        return files


class AutopkgtestArtifact(LocalArtifact):
    """Autopkgtest: encapsulate result of the Autopkgtest run."""

    _category = "debian:autopkgtest"
    data: data_models.DebianAutopkgtest

    @classmethod
    def create(
        cls, artifact_directory: Path, data: data_models.DebianAutopkgtest
    ) -> "AutopkgtestArtifact":
        """Return AutopkgtestArtifact with the files and data set."""
        artifact = cls(category=cls._category, data=data)

        for file in artifact_directory.rglob("*"):
            if not file.is_file():
                # Only add files
                continue

            if file.is_relative_to(artifact_directory / "binaries"):
                # Skip binaries/
                continue

            artifact.add_local_file(file, artifact_base_dir=artifact_directory)

        return artifact


class DebianSystemTarballArtifact(LocalArtifact):
    """
    Contain system.tar.xz file with a Debian.

    Can be used by a chroot, container, etc.
    """

    _category = "debian:system-tarball"
    data: data_models.DebianSystemTarball

    @classmethod
    def create(
        cls, tarball: Path, data: dict[str, Any]
    ) -> "DebianSystemTarballArtifact":
        """Return a DebianSystemTarballArtifact with the tarball file."""
        data = data.copy()
        data["filename"] = tarball.name
        artifact = cls(
            category=cls._category, data=data_models.DebianSystemTarball(**data)
        )

        artifact.add_local_file(tarball)

        return artifact

    @pydantic.validator("files")
    def _validate_file_name_ends_in_tar_xz(
        cls, files: dict[str, Path]  # noqa: U100
    ) -> dict[str, Path]:
        """Check if the artifact contains only one file and it is a .tar.xz."""
        if not len(files) == 1:
            raise ValueError(
                "DebianSystemTarballArtifact does not contain exactly one file"
            )

        if not (name := next(iter(files.keys()))).endswith(".tar.xz"):
            raise ValueError(f"Invalid file name: '{name}'. Expected .tar.xz")

        return files


class BlhcArtifact(LocalArtifact):
    """BlhcArtifact: encapsulate result of the blhc run."""

    _category = "debian:blhc"
    data: data_models.DebianBlhc

    @classmethod
    def create(cls, blhc_output: Path, summary: str) -> "BlhcArtifact":
        """Return a BlhcArtifact with the files set."""
        data = data_models.DebianBlhc(summary=summary)
        artifact = cls(category=cls._category, data=data)

        artifact.add_local_file(blhc_output, override_name="blhc.txt")

        return artifact


class DebianSystemImageArtifact(LocalArtifact):
    """
    Contains a image.tar.xz file with a bootable Debian system.

    Can be used by a VM.
    """

    _category = "debian:system-image"
    data: data_models.DebianSystemImage

    @classmethod
    def create(
        cls, image: Path, data: dict[str, Any]
    ) -> "DebianSystemImageArtifact":
        """Return a DebianSystemImageArtifact with the image file."""
        data = data.copy()
        data["filename"] = image.name
        artifact = cls(
            category=cls._category, data=data_models.DebianSystemImage(**data)
        )

        artifact.add_local_file(image)

        return artifact

    @pydantic.validator("files")
    def _validate_files(
        cls, files: dict[str, Path]  # noqa: U100
    ) -> dict[str, Path]:
        """Check if the artifact contains only one file and it's ending."""
        if not len(files) == 1:
            raise ValueError(
                "DebianSystemImageArtifact does not contain exactly one file"
            )

        name = next(iter(files.keys()))
        if not name.endswith(".tar.xz") and not name.endswith(".qcow2"):
            raise ValueError(
                f"Invalid file name: '{name}'. Expected .tar.xz or qcow2"
            )

        return files
