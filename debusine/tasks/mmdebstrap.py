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

        self._host_sources_file: Optional[Path] = None
        self._chroot_sources_file: Optional[Path] = None

        # keyrings that will be uploaded into the chroot
        self._upload_keyrings: list[Path] = []

        # all the keyrings that have been downloaded
        self._keyrings: list[Path] = []

        # customization_script file
        self._customization_script: Optional[Path] = None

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
        chroot_source = self._chroot_sources_file
        cmd = [
            "mmdebstrap",
            "--mode=unshare",
            "--format=tar",
            "--verbose",
            "--hook-dir=/usr/share/mmdebstrap/hooks/maybe-jessie-or-older",
            # Set "find"'s cwd to "$1". Otherwise, find cwd is the
            # execute_directory as created by FetchExecUploadMixin._execute()
            # which is not readable by the mmdebstrap's subuid (find runs
            # under mmdebstrap's subuid already in --mode=unshare). In this
            # case find fails with
            # "Failed to restore initial working directory"
            (
                '--customize-hook=cd "$1"; '
                "find etc/apt/sources.list.d -type f -delete"
            ),
            (
                f"--customize-hook=upload {chroot_source} "
                "/etc/apt/sources.list.d/file.sources"
            ),
        ]

        # Begin deal with the keyrings
        # Upload keyrings needed in the chroot
        keyrings_dir = "/etc/apt/keyrings-debusine"
        cmd.append(f'--customize-hook=mkdir "$1{keyrings_dir}"')

        for keyring in self._upload_keyrings:
            cmd.append(
                f"--customize-hook=upload {keyring} "
                f"{keyrings_dir}/{keyring.name}"
            )

        # Add --keyring for each keyring downloaded by
        for keyring in self._keyrings:
            cmd.append(f"--keyring={keyring}")

        for repository in self.data["bootstrap_repositories"]:
            if (package := repository.get("keyring_package")) is not None:
                cmd.append(f"--include={package}")
        # End deal with the keyrings

        # customization_script
        if script := self._customization_script:
            script_name = script.name
            cmd.extend(
                [
                    f"--customize-hook=upload {script} /{script_name}",
                    f'--customize-hook=chmod 555 "$1/{script_name}"',
                    f'--customize-hook=chroot "$1" /{script_name}',
                    f'--customize-hook=rm "$1/{script_name}"',
                ]
            )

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
                str(self._host_sources_file),  # sources file
            ]
        )

        return cmd

    def fetch_input(self, destination: Path) -> bool:  # noqa: U100
        """Do nothing: no artifacts need to be downloaded."""
        return True

    def configure_for_execution(self, download_dir: Path) -> bool:
        """Create file.sources and add it into the log."""
        # Create file.sources (keyrings are downloaded, if needed)
        keyrings_dir = download_dir / "keyrings"

        # mmdebstrap uses the subuid for using the keyring files. The directory
        # where the keyring files are saved must be accessible for the
        # mmdebstrap subuid user (and not only by the debusine-worker user).
        download_dir.chmod(0o755)
        keyrings_dir.mkdir(mode=0o755)

        host_sources = self._generate_deb822_sources(
            self.data["bootstrap_repositories"],
            keyrings_dir=keyrings_dir,
            use_signed_by=self.data["bootstrap_options"]["use_signed_by"],
        )

        # Make the files readable by any user (same reason as
        # above for the directory) and add them in self._keyrings
        # so cmdline use them
        for keyring in keyrings_dir.iterdir():
            keyring.chmod(0o644)
            self._keyrings.append(keyring)

        chroot_sources = [host_source.copy() for host_source in host_sources]

        # Change the path of the keyrings from the host paths to the
        # chroot path
        for chroot_source, task_repository in zip(
            chroot_sources, self.data["bootstrap_repositories"]
        ):
            if (signed_by := chroot_source.get("Signed-By")) is None:
                # Nothing needs to be done
                continue

            if task_repository["keyring"]["install"]:
                signed_by_path = Path(signed_by)
                filename = signed_by_path.name
                chroot_source["Signed-By"] = (
                    "/etc/apt/keyrings-debusine/" + filename
                )
                self._upload_keyrings.append(signed_by_path)
            else:
                # The key is not installed in the chroot, no "Signed-By"
                del chroot_source["Signed-By"]

        self._host_sources_file = download_dir / "host.sources"
        self._chroot_sources_file = download_dir / "chroot.sources"

        self._write_deb822s(host_sources, self._host_sources_file)
        self._write_deb822s(chroot_sources, self._chroot_sources_file)

        # Add the host and chroot source files for debugging purposes
        self.append_to_log_file(
            self._host_sources_file.name,
            self._host_sources_file.read_text().splitlines(),
        )

        self.append_to_log_file(
            self._chroot_sources_file.name,
            self._chroot_sources_file.read_text().splitlines(),
        )

        if (script := self.data.get("customization_script")) is not None:
            self._customization_script = download_dir / "customization_script"
            self._customization_script.write_text(script)

        return True

    def upload_artifacts(self, execute_dir: Path, *, execution_success: bool):
        """Upload generated artifacts."""
        if execution_success:
            system_file = execute_dir / self._OUTPUT_SYSTEM_FILE
            artifact = DebianSystemTarballArtifact.create(system_file)
            self.debusine.upload_artifact(
                artifact,
                workspace=self.workspace,
                work_request=self.work_request,
            )
