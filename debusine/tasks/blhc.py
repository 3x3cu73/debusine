# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Task to use blhc in debusine."""
import enum
import functools
import re
import subprocess
from pathlib import Path
from typing import Any, Optional

from debian import debian_support  # type: ignore

try:
    import pydantic.v1 as pydantic
except ImportError:
    import pydantic as pydantic  # type: ignore

from debusine import utils
from debusine.artifacts import BlhcArtifact
from debusine.tasks import BaseTaskData, RunCommandTask


class BlhcVersionParseError(Exception):
    """The output of "blhc --version" cannot be parsed."""


class BlhcInput(BaseTaskData):
    """Input for a blhc task."""

    artifact_id: int


class BlhcOutput(BaseTaskData):
    """Output configuration for a blhc task."""

    source_analysis: bool = True


# Convert to StrEnum on python 3.11+
class BlhcFlags(str, enum.Enum):
    """Possible values for extra_flags."""

    ALL = "--all"
    BINDNOW = "--bindnow"
    BUILDD = "--buildd"
    COLOR = "--color"
    DEBIAN = "--debian"
    LINE_NUMBERS = "--line-numbers"
    PIE = "--pie"

    def __str__(self):
        """Use enum value as string representation."""
        return self.value


class BlhcData(BaseTaskData):
    """In memory task data for the Blhc task."""

    input: BlhcInput
    output: BlhcOutput = pydantic.Field(default_factory=BlhcOutput)
    min_blhc_version: Optional[str] = None
    # Passed to blhc
    extra_flags: list[BlhcFlags] = pydantic.Field(default_factory=list)


class Blhc(RunCommandTask):
    """Task to use blhc (build-log hardening check) in debusine."""

    task_data_type = BlhcData
    data: BlhcData

    TASK_VERSION = 1
    TASK_DATA_SCHEMA = {
        "type": "object",
        "properties": {
            "input": {
                "type": "object",
                "properties": {
                    "artifact_id": {
                        "type": "integer",
                    },
                },
                "required": ["artifact_id"],
                "additionalProperties": False,
            },
            "output": {
                "type": "object",
                "properties": {
                    "source_analysis": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
            "min_blhc_version": {
                "type": "string",
            },
            "extra_flags": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": [
                        "--all",
                        "--bindnow",
                        "--buildd",
                        "--color",
                        "--debian",
                        "--line-numbers",
                        "--pie",
                    ],
                },
                "description": "Passed to blhc",
            },
        },
        "required": ["input"],
    }

    CAPTURE_OUTPUT_FILENAME = "blhc.txt"

    def __init__(self, task_data: dict[str, Any]) -> None:
        """Initialize object."""
        super().__init__(task_data)

        # list of build logs to be checked
        self._blhc_target: Optional[Path] = None

        self._known_flags = [
            "--all",
            "--bindnow",
            "--buildd",
            "--color",
            "--debian",
            "--line-numbers",
            "--pie",
        ]

    def _cmdline(self) -> list[str]:
        """
        Build the blhc command line.

        Use configuration of self.data and self.blhc_target.
        """
        cmd = [
            "blhc",
            "--debian",
        ]

        if extra_flags := self.data.get("extra_flags"):
            for flag in extra_flags:
                # we already checked that the flags are sane...
                cmd.append(flag)

        cmd.append(str(self._blhc_target))

        return cmd

    def fetch_input(self, destination: Path) -> bool:
        """Download the required artifacts."""
        data_input = self.data["input"]

        artifact_id = data_input.get("artifact_id")
        self.fetch_artifact(artifact_id, destination)

        return True

    @classmethod
    def analyze_worker(cls):
        """Report metadata for this task on this worker."""
        metadata = super().analyze_worker()

        available_key = cls.prefix_with_task_name("available")
        blhc_is_available = utils.is_command_available("blhc")
        metadata[available_key] = blhc_is_available

        if blhc_is_available:
            version_key = cls.prefix_with_task_name("blhc-version")
            metadata[version_key] = cls._get_blhc_version()

        return metadata

    def can_run_on(self, worker_metadata: dict[str, Any]) -> bool:  # noqa: U100
        """Check the specified worker can run the requested task."""
        if not super().can_run_on(worker_metadata):
            return False

        available_key = self.prefix_with_task_name("available")
        if not worker_metadata.get(available_key, False):
            return False

        if min_blhc_version := self.data.get("min_blhc_version"):
            version_key = self.prefix_with_task_name("blhc-version")
            worker_blhc_version = worker_metadata[version_key]
            if (
                debian_support.version_compare(
                    worker_blhc_version, min_blhc_version
                )
                < 0
            ):
                self.logger.warning(
                    "blhc is installed at version %s, but task requests "
                    "version %s",
                    worker_blhc_version,
                    min_blhc_version,
                )

                return False

        return True

    def configure_for_execution(self, download_directory: Path) -> bool:
        """
        Find .build files in the input artifacts.

        Set self._blhc_target to the relevant file.

        :param download_directory: where to search the files
        :return: True if valid files were found
        """
        build_files = utils.find_files_suffixes(download_directory, [".build"])

        if len(build_files) == 0:
            list_of_files = sorted(map(str, download_directory.iterdir()))
            self.append_to_log_file(
                "configure_for_execution.log",
                [
                    f"No *.build files to be analyzed. "
                    f"Files: {list_of_files}"
                ],
            )
            return False

        self._blhc_target = build_files[0]

        return True

    def upload_artifacts(
        self, exec_directory: Path, *, execution_success: bool  # noqa: U100
    ):
        """Upload the BlhcArtifact with the files and relationships."""
        if not self.debusine:
            raise AssertionError("self.debusine not set")

        blhc_file = exec_directory / self.CAPTURE_OUTPUT_FILENAME

        blhc_artifact = BlhcArtifact.create(blhc_output=blhc_file)

        blhc_artifact.data["summary"] = "blhc output data"

        uploaded = self.debusine.upload_artifact(
            blhc_artifact,
            workspace=self.workspace,
            work_request=self.work_request,
        )

        for source_artifact_id in self._source_artifacts_ids:
            self.debusine.relation_create(
                uploaded.id, source_artifact_id, "relates-to"
            )

    def run_cmd_succeeded(
        self, returncode: Optional[int]  # noqa: U100
    ) -> bool:
        """Return success here. The code will be checked in task_succeeded."""
        return returncode is not None

    def task_succeeded(
        self, returncode: Optional[int], execute_directory: Path  # noqa: U100
    ) -> bool:
        """
        Evaluate task output and return success.

        We don't actually check the output, but use the return code of
        blhc.

        :return: True for success, False failure.
        """
        return returncode in [0, 1]

    @classmethod
    def _get_blhc_version(cls) -> str:
        out = subprocess.check_output(
            ["blhc", "--version"],
            encoding="utf-8",
            errors="ignore",
            text=True,
        )

        m = re.match("blhc (.*)  Copyright", out)

        if m is None:
            raise BlhcVersionParseError(out)

        return m.group(1)

    @functools.cached_property
    def _blhc_version(self) -> str:
        return self._get_blhc_version()
