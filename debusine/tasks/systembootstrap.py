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
import tempfile
from pathlib import Path
from typing import Optional

from debian.deb822 import Deb822

import requests

from debusine.tasks import Task


class SystemBootstrap(abc.ABC, Task):
    """Implement ontology SystemBootstrap."""

    TASK_VERSION = "1.0"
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

    def __init__(self):
        """Initialize object."""
        super().__init__()

        # Contains the repositories.sources deb822 files and the download
        # keyrings (if any are downloaded).
        self._sources_directory: Optional[tempfile.TemporaryDirectory] = None

    def configure(self, task_data):
        """Handle SystemBootstrap configuration."""
        super().configure(task_data)

        # Handle default values
        for i, repository in enumerate(self.data["bootstrap_repositories"]):
            repository.setdefault("types", ["deb"])
            repository.setdefault("check_signature_with", "system")
            if (keyring := repository.get("keyring")) is not None:
                keyring.setdefault("install", False)

            if repository["check_signature_with"] == "external":
                if "keyring" not in repository:
                    raise ValueError(
                        f"repository['{i}'] requires 'keyring': "
                        f"'check_signature_with' is set to 'external'"
                    )

    @staticmethod
    def _deb822_source(repository: dict, keyring_directory: Path) -> Deb822:
        """
        Create a deb822 from repository as self.TASK_DATA_SCHEMA.

        Download key rings into keyring_directory.
        """
        deb822 = Deb822()

        deb822["Types"] = " ".join(repository["types"])
        deb822["URIs"] = repository["mirror"]
        deb822["Suites"] = repository["suite"]
        deb822["Components"] = " ".join(repository["components"])

        if repository["check_signature_with"] == "no-check":
            deb822["Trusted"] = "yes"

        if repository["check_signature_with"] == "external":
            # Disable auto-deletion: the file will be deleted together
            # with keyring_directory when the Task finishes
            file = tempfile.NamedTemporaryFile(
                dir=keyring_directory,
                prefix="key-ring-repo-",
                suffix=".gpg",
                delete=False,
            )
            r = requests.get(repository["keyring"]["url"], allow_redirects=True)

            Path(file.name).write_bytes(r.content)

            deb822["Signed-By"] = file.name

        return deb822

    def _create_deb822_sources(self, directory: Path) -> Path:
        """
        Create a deb822 file with the repositories.

        :param directory: write into directory / "sources.list" and, if
          any keyring is downloaded, write it into:
          repositories_path / "gpg" / key-ring-repo-XXXX.gpg
        """
        (gpg_directory := directory / "gpg").mkdir()

        deb822_source_file = directory / "systembootstrap.sources"

        with deb822_source_file.open("wb") as f:
            for repository in self.data["bootstrap_repositories"]:
                deb822_source = self._deb822_source(repository, gpg_directory)
                deb822_source.dump(f)
                f.write(b"\n")

        return deb822_source_file

    @abc.abstractmethod
    def _cmdline(self) -> list[str]:
        raise NotImplementedError()
