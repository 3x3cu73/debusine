# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Ontology definition of SystemBootstrap."""
import abc
import enum
import re
import tempfile
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin

from debian.deb822 import Deb822, Release

import requests

import yaml

try:
    import pydantic.v1 as pydantic
except ImportError:
    import pydantic as pydantic  # type: ignore

from debusine.client.exceptions import ContentValidationError
from debusine.client.utils import get_url_contents_sha256sum
from debusine.tasks import BaseTaskData, RunCommandTask


# Convert to StrEnum on python 3.11+
class SystemBootstrapOptionsVariant(str, enum.Enum):
    """Possible values for system bootstrap variant."""

    BUILDD = "buildd"
    MINBASE = "minbase"

    def __str__(self):
        """Use enum value as string representation."""
        return self.value


# Currently needed by SimpleSystemImageBuild, workaround for
# https://github.com/yaml/pyyaml/issues/722
yaml.SafeDumper.add_representer(
    SystemBootstrapOptionsVariant,
    yaml.representer.SafeRepresenter.represent_str,
)


class SystemBootstrapOptions(BaseTaskData):
    """Structure of SystemBootstrap options."""

    architecture: str
    variant: Optional[SystemBootstrapOptionsVariant] = None
    extra_packages: list[str] = pydantic.Field(default_factory=list)


# Convert to StrEnum on python 3.11+
class SystemBootstrapRepositoryType(str, enum.Enum):
    """Possible values for repository types."""

    DEB = "deb"
    DEB_SRC = "deb-src"

    def __str__(self):
        """Use enum value as string representation."""
        return self.value


# Convert to StrEnum on python 3.11+
class SystemBootstrapRepositoryCheckSignatureWith(str, enum.Enum):
    """Possible values for check_signature_with."""

    SYSTEM = "system"
    EXTERNAL = "external"
    NO_CHECK = "no-check"

    def __str__(self):
        """Use enum value as string representation."""
        return self.value


class SystemBootstrapRepositoryKeyring(BaseTaskData):
    """Description of a repository keyring."""

    url: pydantic.AnyUrl
    sha256sum: Optional[str] = None
    install: bool = False


class SystemBootstrapRepository(BaseTaskData):
    """Description of one repository in SystemBootstrapData."""

    mirror: str
    suite: str
    types: list[SystemBootstrapRepositoryType] = pydantic.Field(
        default_factory=lambda: [SystemBootstrapRepositoryType.DEB]
    )
    components: list[str] = pydantic.Field(default_factory=list)
    check_signature_with: SystemBootstrapRepositoryCheckSignatureWith = (
        SystemBootstrapRepositoryCheckSignatureWith.SYSTEM
    )
    keyring_package: Optional[str] = None
    keyring: Optional[SystemBootstrapRepositoryKeyring] = None

    # FIXME: pydantic 1 validators are class methods, and pydantic mandates the
    # first argument to be `cls`; however calling it anything other than `self`
    # makes flake8 complain about an unused argument
    @pydantic.validator("types", "components")
    def _check_not_empty(cls, value: list[Any]) -> list[Any]:  # noqa: U100
        """Enforce a list to not be empty."""
        if not value:
            # FIXME: I have not found a way to test this, and at the same time
            # not found a guarantee in pydantic 1 documentation that a
            # mandatory list is always enforced as non-empty
            raise ValueError("list must not be empty")  # pragma: no cover
        return value

    # FIXME: pydantic 1 validators are class methods, and pydantic mandates the
    # first argument to be `cls`; however calling it anything other than `self`
    # makes flake8 complain about an unused argument
    @pydantic.validator("types", "components")
    def _check_unique(cls, value: list[Any]) -> list[Any]:  # noqa: U100
        """Enforce uniqueness in list elements."""
        seen: set[Any] = set()
        for val in value:
            if val in seen:
                raise ValueError(
                    f"list must have unique values ({val!r} repeats)"
                )
            seen.add(val)
        return value

    # FIXME: pydantic 1 validators are class methods, and pydantic mandates the
    # first argument to be `cls`; however calling it anything other than `self`
    # makes flake8 complain about an unused argument
    @pydantic.root_validator
    def _check_external_keyring(cls, values: Any) -> Any:  # noqa: U100
        """Require keyring if check_signature_with is external."""
        if (
            values.get("check_signature_with")
            == SystemBootstrapRepositoryCheckSignatureWith.EXTERNAL
        ):
            if values.get("keyring") is None:
                raise ValueError(
                    "repository requires 'keyring': "
                    "'check_signature_with' is set to 'external'"
                )
        return values


class SystemBootstrapData(BaseTaskData):
    """Base for in-memory class data for SystemBootstrap tasks."""

    bootstrap_options: SystemBootstrapOptions
    bootstrap_repositories: list[SystemBootstrapRepository]
    customization_script: Optional[str] = None

    # FIXME: pydantic 1 validators are class methods, and pydantic mandates the
    # first argument to be `cls`; however calling it anything other than `self`
    # makes flake8 complain about an unused argument
    @pydantic.validator("bootstrap_repositories")
    def _check_not_empty(cls, value: list[Any]) -> list[Any]:  # noqa: U100
        """Enforce a list to not be empty."""
        if not value:
            # FIXME: I have not found a way to test this, and at the same time
            # not found a guarantee in pydantic 1 documentation that a
            # mandatory list is always enforced as non-empty
            raise ValueError("list must not be empty")  # pragma: no cover
        return value


class SystemBootstrap(abc.ABC, RunCommandTask):
    """Implement ontology SystemBootstrap."""

    TASK_VERSION = 1
    TASK_DATA_SCHEMA = {
        "type": "object",
        "required": ["bootstrap_options", "bootstrap_repositories"],
        "additionalProperties": False,
        "properties": {
            "bootstrap_options": {
                "type": "object",
                "additionalProperties": False,
                "required": ["architecture"],
                "properties": {
                    "variant": {
                        "type": "string",
                        "enum": [
                            "buildd",
                            "minbase",
                        ],
                    },
                    "extra_packages": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "architecture": {"type": "string"},
                },
            },
            "bootstrap_repositories": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": [
                        "mirror",
                        "suite",
                    ],
                    "properties": {
                        "types": {
                            "type": "array",
                            "minItems": 1,
                            "uniqueItems": True,
                            "items": {
                                "type": "string",
                                "enum": ["deb", "deb-src"],
                            },
                        },
                        "mirror": {"type": "string"},
                        "suite": {
                            "type": "string",
                        },
                        "components": {
                            "type": "array",
                            "uniqueItems": True,
                            "items": {
                                "type": "string",
                            },
                        },
                        "check_signature_with": {
                            "type": "string",
                            "enum": ["system", "external", "no-check"],
                        },
                        "keyring_package": {"type": "string"},
                        "keyring": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["url"],
                            "properties": {
                                "url": {"type": "string", "format": "uri"},
                                "sha256sum": {"type": "string"},
                                "install": {"type": "boolean"},
                            },
                        },
                    },
                },
            },
            "customization_script": {
                "type": "string",
            },
        },
    }

    @staticmethod
    def _download_key(
        repository: dict[str, Any], *, keyring_directory: Path
    ) -> str:
        keyring, actual_sha256sum = get_url_contents_sha256sum(
            repository["keyring"]["url"], 100 * 1024 * 1024
        )

        if (expected := repository["keyring"].get("sha256sum")) is not None:
            if actual_sha256sum != expected:
                raise ContentValidationError(
                    f"sha256 mismatch for keyring repository "
                    f"{repository['mirror']}. "
                    f"Actual: {actual_sha256sum} expected: {expected}"
                )

        # Disable auto-deletion: the file will be deleted together
        # with keyring_directory when the RunCommandTask finishes
        file = tempfile.NamedTemporaryFile(
            dir=keyring_directory,
            prefix="keyring-repo-",
            suffix=".asc",
            delete=False,
        )
        Path(file.name).write_bytes(keyring)
        return file.name

    @classmethod
    def _deb822_source(
        cls,
        # TODO: Give repository a more precise type once SystemBootstrap's
        # task data schema has been converted to pydantic.
        repository: dict[str, Any],
        *,
        keyring_directory: Path,
        use_signed_by: bool,
    ) -> Deb822:
        """
        Create a deb822 from repository and return it.

        :raise: ContentValidationError if the repository["keyring"]["sha256sum"]
          does not match the one from the downloaded keyring
        :param keyring_directory: directory to save the gpg keys
        :param use_signed_by: add Signed-By in the repository
        :return: repository
        """
        deb822 = Deb822()

        deb822["Types"] = " ".join(repository["types"])
        deb822["URIs"] = repository["mirror"]
        deb822["Suites"] = repository["suite"]

        if (components := repository.get("components")) is None:
            components = cls._list_components_for_suite(
                repository["mirror"], repository["suite"]
            )

        deb822["Components"] = " ".join(components)

        if repository["check_signature_with"] == "no-check":
            deb822["Trusted"] = "yes"

        if repository["check_signature_with"] == "external":
            key_file = SystemBootstrap._download_key(
                repository, keyring_directory=keyring_directory
            )

            if use_signed_by:
                deb822["Signed-By"] = key_file

        return deb822

    @classmethod
    def _write_deb822s(cls, deb822s: list[Deb822], destination: Path):
        with destination.open("wb") as f:
            for deb822 in deb822s:
                deb822.dump(f)
                f.write(b"\n")

    def _generate_deb822_sources(
        self,
        # TODO: Give repositories a more precise type once SystemBootstrap's
        # task data schema has been converted to pydantic.
        repositories: list[dict[str, Any]],
        *,
        keyrings_dir: Path,
        use_signed_by: bool,
    ) -> list[Deb822]:
        """
        Return list of Deb822 repositories.

        :param keyrings_dir: write gpg keys into it.
        :use_signed_by: if True, add Signed-By to the repository with the path
          to the file.
        """
        deb822s = []
        for repository in repositories:
            deb822s.append(
                self._deb822_source(
                    repository,
                    keyring_directory=keyrings_dir,
                    use_signed_by=use_signed_by,
                )
            )

        return deb822s

    @classmethod
    def _list_components_for_suite(
        cls, mirror_url: str, suite: str
    ) -> list[str]:
        """
        Return components listed in the Release file.

        :raises ValueError: if components cannot be found or invalid names.
        """
        release_url = urljoin(mirror_url + "/", f"dists/{suite}/Release")
        try:
            components = Release(requests.get(release_url).iter_lines())[
                "components"
            ].split()
        except KeyError:
            raise ValueError(f"Cannot find components in {release_url}")

        for component in components:
            if re.search("^[A-Za-z][-/A-Za-z]*$", component) is None:
                raise ValueError(
                    f'Invalid component name from {release_url}: '
                    f'"{component}" must start with [A-Za-z] and have only '
                    f'[-/A-Za-z] characters'
                )

        return components
