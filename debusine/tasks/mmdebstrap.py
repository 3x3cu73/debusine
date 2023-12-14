# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""MMDebstrap Task, extending the SystemBootstrap ontology."""
from pathlib import Path
from typing import Optional

from debusine.artifacts.local_artifact import DebianSystemTarballArtifact
from debusine.tasks._task_mixins import (
    FetchExecUploadMixin,
    TaskRunCommandMixin,
)
from debusine.tasks.systembootstrap import SystemBootstrap


class MmDebstrap(FetchExecUploadMixin, TaskRunCommandMixin, SystemBootstrap):
    """Implement MmDebstrap: extends the ontology SystemBootstrap."""

    _OUTPUT_SYSTEM_FILE = "system.tar.xz"

    def __init__(self, *args, **kwargs):
        """Initialize MmDebstrap."""
        super().__init__(*args, **kwargs)
        self._sources_file: Optional[Path] = None

        # Task MmDebstrap extends SystemBootstrap with a new property
        # in "bootstrap_options": "use_signed_by"
        self.TASK_DATA_SCHEMA["properties"]["bootstrap_options"]["properties"][
            "use_signed_by"
        ] = {"type": "boolean"}

        self.TASK_DATA_SCHEMA["properties"]["bootstrap_options"]["properties"][
            "variant"
        ]["enum"].extend(
            [
                "-",
                "apt",
                "custom",
                "debootstrap",
                "essential",
                "extract",
                "important",
                "required",
                "standard",
            ]
        )

    def configure(self, task_data):
        """Handle MmDebstrap configuration."""
        super().configure(task_data)

        self.data["bootstrap_options"].setdefault("use_signed_by", True)

    def _cmdline(self) -> list[str]:
        """
        Return mmdebstrap command line.

        Use configuration of self.data.
        """
        cmd = [
            "mmdebstrap",
            "--mode=unshare",
            "--format=tar",
            "--verbose",
            "--hook-dir=/usr/share/mmdebstrap/hooks/maybe-jessie-or-older",
        ]

        if (
            variant := self.data["bootstrap_options"].get("variant")
        ) is not None:
            cmd.append(f"--variant={variant}")

        if (
            extra_packages := self.data["bootstrap_options"].get(
                "extra_packages"
            )
        ) is not None:
            cmd.append("--include=" + ",".join(extra_packages))

        cmd.extend(
            [
                "",  # suite (defaults the one in sources_file.name
                self._OUTPUT_SYSTEM_FILE,  # output file
                "",  # mirror: defaults to the one in sources_file.name
                str(self._sources_file),  # sources file
            ]
        )

        return cmd

    def fetch_input(self, destination: Path) -> bool:  # noqa: U100
        """Do nothing: no artifacts need to be downloaded."""
        return True

    def configure_for_execution(self, download_directory: Path) -> bool:
        """Create file.sources and add it into the log."""
        # Create file.sources (keyrings are downloaded, if needed)
        self._sources_file = self._create_deb822_sources(download_directory)

        self.append_to_log_file(
            "file.sources",
            [
                "-------",
                f"Contents of {self._sources_file}",
                *self._sources_file.read_text().splitlines(),
            ],
        )
        return True

    def upload_artifacts(
        self, execute_directory: Path, *, execution_success: bool
    ):
        """Upload generated artifacts."""
        if execution_success:
            system_file = execute_directory / self._OUTPUT_SYSTEM_FILE
            artifact = DebianSystemTarballArtifact.create(system_file)
            self.debusine.upload_artifact(
                artifact,
                workspace=self.workspace,
                work_request=self.work_request,
            )
