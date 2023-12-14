# Copyright 2023 The Debusine developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for SystemBootstrap class."""
import copy
from pathlib import Path
from typing import Optional
from unittest import TestCase

from debian.deb822 import Deb822

import jsonschema

import responses

from debusine.tasks.systembootstrap import SystemBootstrap
from debusine.tasks.tests.helper_mixin import TaskHelperMixin
from debusine.test import TestHelpersMixin


class SystemBootstrapImpl(SystemBootstrap):
    """Implementation of SystemBootstrap ontology."""

    def _cmdline(self) -> list[str]:
        return []  # pragma: no cover


class SystemBootstrapTests(TestHelpersMixin, TaskHelperMixin, TestCase):
    """Tests SystemBootstrap class."""

    SAMPLE_TASK_DATA = {
        "bootstrap_options": {
            "architecture": "amd64",
            "variant": "buildd",
            "extra_packages": ["hello"],
        },
        "bootstrap_repositories": [
            {
                "mirror": "https://deb.debian.org/deb",
                "suite": "bookworm",
                "components": ["main", "contrib"],
                "check_signature_with": "system",
            },
            {
                "types": ["deb-src"],
                "mirror": "https://example.com",
                "suite": "bullseye",
                "components": ["main"],
                "check_signature_with": "external",
                "keyring": {"url": "https://example.com/keyring"},
            },
        ],
    }

    def setUp(self):
        """Initialize test."""
        self.task = SystemBootstrapImpl()
        self.configure_task()

    def test_configure_task(self):
        """Ensure self.SAMPLE_TASK_DATA is valid."""
        self.configure_task(self.SAMPLE_TASK_DATA)

        # Test default options
        sample_repositories = self.SAMPLE_TASK_DATA["bootstrap_repositories"]
        actual_repositories = self.task.data["bootstrap_repositories"]

        # First sample repository does not have "types" nor
        # "signed_signature_with"
        self.assertNotIn("types", sample_repositories[0])
        self.assertNotIn("signed_signature_with", sample_repositories[0])
        # They are assigned to the default values
        self.assertEqual(actual_repositories[0]["types"], ["deb"])
        self.assertEqual(
            actual_repositories[0]["check_signature_with"], "system"
        )

        #  Second sample repository has "types" / "signed_signature_with" as
        # per SAMPLE_TASK_DATA
        self.assertEqual(sample_repositories[1]["types"], ["deb-src"])
        self.assertEqual(
            actual_repositories[1]["check_signature_with"], "external"
        )

        # Second sample repository did not have ["keyring"]["install"]
        self.assertNotIn("install", sample_repositories[1]["keyring"])

        # Install was assigned to the default value
        self.assertEqual(actual_repositories[1]["keyring"]["install"], False)

    def test_configure_task_raise_value_error_missing_keyring(self):
        """configure_task() raise ValueError: missing keyring parameter."""
        task_data = copy.deepcopy(self.SAMPLE_TASK_DATA)
        task_data["bootstrap_repositories"][0][
            "check_signature_with"
        ] = "external"

        msg = (
            r"repository\['0'\] requires 'keyring': 'check_signature_with' "
            r"is set to 'external'"
        )

        with self.assertRaisesRegex(ValueError, msg):
            self.configure_task(task_data)

    def create_and_validate_repo(
        self, check_signature_with: str, *, keyring_url: Optional[str] = None
    ):
        """Create a basic repository, validates and return it."""
        repository = {
            "types": ["deb"],
            "mirror": "https://example.com",
            "suite": "bullseye",
            "components": ["main", "contrib"],
            "check_signature_with": check_signature_with,
        }

        if keyring_url is not None:
            repository["keyring"] = {"url": keyring_url}

        jsonschema.validate(
            repository,
            self.task.TASK_DATA_SCHEMA["properties"]["bootstrap_repositories"][
                "items"
            ],
        )

        return repository

    def test_deb822_source(self):
        """Generate a correct Deb822 sources file."""
        repository = self.create_and_validate_repo("system")

        actual = self.task._deb822_source(
            repository, self.create_temporary_directory()
        )

        expected = {
            "Types": "deb",
            "URIs": "https://example.com",
            "Suites": "bullseye",
            "Components": "main contrib",
        }

        self.assertEqual(actual, expected)

    def test_deb822_source_signature_no_check(self):
        """Generate Deb822 with "trusted"."""
        repository = self.create_and_validate_repo("no-check")

        actual = self.task._deb822_source(
            repository, self.create_temporary_directory()
        )

        self.assertEqual(actual["Trusted"], "yes")

    @responses.activate
    def test_deb822_source_file_download_signature(self):
        """Generate Deb822 and downloads a signature file."""
        keyring_contents = b"some-key-ring"
        keyring_url = "https://example.com/keyring_file.txt"
        keyring_directory = self.create_temporary_directory()

        repository = self.create_and_validate_repo(
            "external", keyring_url=keyring_url
        )

        responses.add(
            responses.GET, repository["keyring"]["url"], body=keyring_contents
        )

        actual = self.task._deb822_source(repository, keyring_directory)

        signed_by_keyring = Path(actual["Signed-By"])
        self.assertEqual(signed_by_keyring.read_bytes(), keyring_contents)

        # It was created in the correct directory
        self.assertIs(signed_by_keyring.is_relative_to(keyring_directory), True)

    def test_create_deb822_sources_file(self):
        """
        Assert _create_deb822_sources() write Deb822 file.

        The file is created in in directory / file.sources.
        """
        directory = self.create_temporary_directory()
        sources_file = self.task._create_deb822_sources(directory)

        self.assertTrue(sources_file.exists())

        repositories = self.SAMPLE_TASK_DATA["bootstrap_repositories"]
        count = 0
        with sources_file.open() as f:
            for actual, expected in zip(
                Deb822.iter_paragraphs(f), repositories
            ):
                self.assertEqual(actual["URIs"], expected["mirror"])
                count += 1

        self.assertEqual(count, len(repositories))
