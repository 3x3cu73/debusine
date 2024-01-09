#!/usr/bin/env python3

# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""
Debusine integration tests.

Test autopkgtest related code.
"""

import logging
import subprocess
import unittest
from pathlib import Path

from utils.client import Client
from utils.common import Configuration, launch_tests
from utils.integration_test_helpers_mixin import IntegrationTestHelpersMixin
from utils.server import DebusineServer
from utils.worker import Worker

import yaml

from debusine.test import TestHelpersMixin


logger = logging.getLogger(__name__)


class IntegrationTaskAutopkgtestTests(
    TestHelpersMixin, IntegrationTestHelpersMixin, unittest.TestCase
):
    """
    Integration test for the autopkgtest task.

    These tests assume:
    - debusine-server is running
    - debusine-worker is running (connected to the server)
    - debusine-client is correctly configured
    """

    TASK_NAME = "autopkgtest"

    def setUp(self):
        """Initialize test."""
        # If debusine-server or nginx was launched just before the
        # integration-tests-autopkgtest.py is launched the debusine-server
        # might not be yet available. Let's wait for the debusine-server to be
        # reachable if it's not ready yet
        self.assertTrue(
            DebusineServer.wait_for_server_ready(),
            'debusine-server should be available (in '
            f'{Configuration.BASE_URL}) before the integration tests are ran',
        )

        self.architecture = subprocess.check_output(
            ["dpkg", "--print-architecture"], text=True
        ).strip()
        self.environment_id = self.find_system_image(suite="bookworm")

        self.worker = Worker()

    def find_system_image(
        self, *, suite: str, category: str = "debian:system-tarball"
    ) -> str:
        """
        Find the most recent image of suite to build with.

        Return the artifact ID.
        """
        work_requests = Client.execute_command("list-work-requests")["results"]
        for work_request in work_requests:
            task_data = work_request["task_data"]
            if (
                work_request["status"] == "completed"
                and work_request["result"] == "success"
                and work_request["task_name"] == "mmdebstrap"
                and task_data["bootstrap_options"]["variant"] == "apt"
                and len(task_data["bootstrap_repositories"]) == 1
                and task_data["bootstrap_repositories"][0]["suite"] == suite
            ):
                # Load the artifacts
                work_request = Client.execute_command(
                    "show-work-request", work_request["id"]
                )
                for artifact in work_request["artifacts"]:
                    if artifact["category"] == category:
                        return artifact["id"]
        raise Exception("No bookworm debian:system-tarball found")

    def test_autopkgtest(self):
        """Create an autopkgtest job: download the artifact and build."""
        if "bullseye" in Path("/etc/os-release").read_text():
            self.skipTest("hello in bullseye does not have autopkgtest tests")

        source_artifact_id = self.create_artifact_source("hello")
        binary_artifact_id = self.create_artifact_binary("hello")

        task_data = {
            "input": {
                "source_artifact_id": source_artifact_id,
                "binary_artifacts_ids": [binary_artifact_id],
            },
            "architecture": self.architecture,
            "environment_id": self.environment_id,
            "backend": "unshare",
        }

        work_request_id = Client.execute_command(
            "create-work-request",
            self.TASK_NAME,
            stdin=yaml.safe_dump(task_data),
        )["work_request_id"]

        # The worker should get the new work request and start executing it
        status = Client.wait_for_work_request_completed(
            work_request_id, "success"
        )
        if not status:
            self.print_work_request_debug_logs(work_request_id)
        self.assertTrue(status)

        work_request = Client.execute_command(
            "show-work-request", work_request_id
        )

        debian_autopkgtest_artifacts = 0
        for artifact in work_request["artifacts"]:
            if artifact["category"] == "debian:autopkgtest":
                debian_autopkgtest_artifacts += 1

                # Expected testinfo.json in the artifact
                self.assertIn("testinfo.json", artifact["files"].keys())

                # Check some of the data contents
                self.assertIn("results", artifact["data"])
                self.assertIn("source_package", artifact["data"])

        self.assertEqual(debian_autopkgtest_artifacts, 1)


if __name__ == '__main__':
    launch_tests("Task autopkgtest integration tests for debusine")
