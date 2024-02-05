# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Helper mixin for the integration tests."""
import subprocess
import tempfile
from pathlib import Path

import requests

from utils.client import Client

from debusine.test import TestHelpersMixin


class IntegrationTestHelpersMixin(TestHelpersMixin):
    """Utility methods for the integration tests."""

    @staticmethod
    def _create_artifact(
        package_name: str, apt_get_command: str, artifact_type: str
    ) -> int:
        """
        Create an artifact.

        :param package_name: package contained in the artifact.
        :param apt_get_command: e.g. "source", "download".
        :param artifact_type: type of artifact (e.g. debian:source-package,
          debian:binary-packages).
        """
        with tempfile.TemporaryDirectory(
            prefix="debusine-integration-tests-"
        ) as temp_directory:
            temp_path = Path(temp_directory)

            subprocess.check_call(
                ["apt-get", apt_get_command, "--download-only", package_name],
                cwd=temp_path,
            )

            files = temp_path.iterdir()

            artifact_id = Client.execute_command(
                "create-artifact",
                artifact_type,
                "--workspace",
                "System",
                "--upload",
                *files,
            )["artifact_id"]

            return artifact_id

    @classmethod
    def create_artifact_source(cls, package_name: str) -> int:
        """Create a source artifact with hello files."""
        return cls._create_artifact(
            package_name, "source", "debian:source-package"
        )

    @classmethod
    def create_artifact_binary(cls, package_name: str) -> int:
        """Create a binary artifact."""
        return cls._create_artifact(
            package_name, "download", "debian:binary-packages"
        )

    @classmethod
    def create_artifact_upload(cls, package_names: list[str]) -> int:
        """Create an upload artifact containing some binary packages."""
        with tempfile.TemporaryDirectory(
            prefix="debusine-integration-tests-"
        ) as temp_directory:
            temp_path = Path(temp_directory)

            for package_name in package_names:
                subprocess.check_call(
                    ["apt-get", "download", "--download-only", package_name],
                    cwd=temp_path,
                )

            files = sorted(temp_path.iterdir())
            changes_file = temp_path / f"{package_names[0]}.changes"
            cls.write_changes_file(changes_file, files)

            return Client.execute_command(
                "import-debian-artifact",
                "--workspace",
                "System",
                changes_file,
            )["artifact_id"]

    @staticmethod
    def create_artifact_build_logs(package_name: str, architecture: str) -> int:
        """
        Create a build-log artifact.

        :param package_name: package contained in the artifact.
        :param architecture: architecture for the build log
        """
        with tempfile.TemporaryDirectory(
            prefix="debusine-integration-tests-"
        ) as temp_directory:
            temp_directory = Path(temp_directory)
            artifact_type = "debian:package-build-log"

            subprocess.check_call(
                ["getbuildlog", package_name, "last", architecture],
                cwd=temp_directory,
            )

            files = temp_directory.iterdir()
            for f in files:
                f.rename(f.with_suffix(".build"))
            files = temp_directory.iterdir()

            artifact_id = Client.execute_command(
                "create-artifact",
                artifact_type,
                "--workspace",
                "System",
                "--upload",
                *files,
            )["artifact_id"]

            return artifact_id

    @staticmethod
    def print_work_request_debug_logs(work_request_id: int):
        """Print work request's log's - used for debugging."""
        work_request = Client.execute_command(
            "show-work-request", work_request_id
        )

        for artifact in work_request["artifacts"]:
            if artifact["category"] == "debusine:work-request-debug-logs":
                for path, file_information in artifact["files"].items():
                    print("------ FILE:", path)
                    print(">>>>>>>>>>>")
                    print(requests.get(file_information["url"]).text)
                    print("<<<<<<<<<<<")

    @staticmethod
    def find_system_image(
        *, suite: str, category: str = "debian:system-tarball"
    ) -> int:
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
        raise Exception(f"No {suite} {category} found")
