# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""The unshare executor backend."""
import shlex
import shutil
import subprocess
import tempfile
from contextlib import ExitStack
from pathlib import Path, PurePath
from subprocess import CompletedProcess
from typing import Any, AnyStr, Literal, Optional, Union, overload

from debusine import utils
from debusine.client.debusine import Debusine
from debusine.client.models import ArtifactResponse
from debusine.tasks.executors.base import (
    ExecutorInterface,
    ImageNotDownloadedError,
    InstanceInterface,
    InstanceNotRunning,
    InstanceRunning,
)
from debusine.tasks.executors.images import ImageCache


class UnshareExecutor(ExecutorInterface, backend_name="unshare"):
    """Support the unshare(1) executor."""

    system_image: ArtifactResponse
    _image_cache: ImageCache
    _local_path: Optional[Path] = None

    def __init__(
        self,
        debusine_api: Debusine,
        system_image_id: int,
    ):
        """
        Instantiate an UnshareExecutor.

        :param debusine_api: The object to use the debusine client API.
        :param system_image_id: An artifact id pointing to the system tarball.
        """
        self._image_cache = ImageCache(debusine_api)
        self._extracted: Optional[Path] = None
        self.system_image = self._image_cache.image_artifact(system_image_id)

    @staticmethod
    def available() -> bool:
        """Determine whether this executor is available for operation."""
        return utils.is_command_available(UnshareInstance.unshare_command)

    def download_image(self) -> str:
        """
        Make the image available locally.

        Fetch the image from artifact storage, if it isn't already available,
        and make it available locally.

        Return a path to the image or name, as appropriate for the backend.
        """
        self._local_path = self._image_cache.download_image(self.system_image)
        return self.image_name()

    def image_name(self) -> str:
        """Return the path to the downloaded image."""
        if self._local_path is None:
            raise ImageNotDownloadedError()
        return str(self._local_path)

    def create(self) -> "UnshareInstance":
        """
        Create an UnshareInstance using the downloaded image.

        Returns a new, stopped UnshareInstance.
        """
        if self._local_path is None:
            raise InstanceNotRunning(
                "UnshareExecutor.download_image() should have "
                "been called and set self._local_path"
            )

        return UnshareInstance(self._local_path)

    def autopkgtest_virt_args(self) -> list[str]:
        """Generate the arguments to pass to autopkgtest-virt-$backend."""
        if self._local_path is None:
            raise ImageNotDownloadedError()
        return [
            "--arch",
            self.system_image.data["architecture"],
            "--release",
            self.system_image.data["codename"],
            "--tarball",
            str(self._local_path),
        ]

    def sbuild_args(self) -> list[str]:
        """Generate the arguments to pass to sbuild."""
        if self._local_path is None:
            raise ImageNotDownloadedError()

        distribution = self.system_image.data["codename"]
        return [
            "--chroot-mode=unshare",
            f"--chroot={self._local_path}",
            f"--dist={distribution}",
        ]


class UnshareInstance(InstanceInterface):
    """Support instances of the unshare(1) executor."""

    unshare_command = "unshare"
    _unshare_default_args = ["--map-users=auto", "--map-groups=auto"]

    def __init__(self, image: Path):
        """Initialize the object."""
        super().__init__()
        self._image = image
        self._extracted: Optional[Path] = None

    @property
    def _root(self) -> Path:
        if self._extracted is None:
            raise InstanceNotRunning(
                "UnshareInstance.start() must be called before using _root"
            )
        return self._extracted / "root"

    def start(self) -> None:
        """Start the instance, making it ready to run commands."""
        if self._extracted is not None:
            raise InstanceRunning("Cannot start a started instance")

        # extracted directory is deleted by UnshareInstance.stop()
        self._extracted = Path(
            tempfile.mkdtemp(prefix="debusine-executor-unshare-")
        )

        # The directory, by default, has permissions 700. To extract the
        # file using subuids it needs wider permissions
        # If the directory that mkdtemp() used is restricted to the invoking
        # user (private tmp): then the permission of self._extracted.parent
        # may be insufficient to allow extraction in that namespace.
        self._extracted.chmod(0o755)

        self._root.mkdir()

        # Make / dir of the environment owned by "root:root" (1:1) in the
        # environment namespace
        # E.g. debusine-worker owns self._root. After the chown it's owned
        # by the first subuid:subgid of the user (which will be root:root
        # in the chroot)
        self._run_unshare_command(
            ["--map-root-user", "chown", "1:1", str(self._root)]
        )
        self._run_unshare_command(
            [
                "--setuid=0",
                "--setgid=0",
                "tar",
                "-C",
                str(self._root),
                "--xz",
                "-x",
            ],
            stdin_path=self._image,
        )

    def stop(self) -> None:
        """Stop the instance: delete the directory."""
        if self._extracted is None:
            raise InstanceNotRunning("stop() cannot stop an stopped instance")

        self._run_unshare_command(
            ["--map-root-user", "rm", "-rf", str(self._root)]
        )
        shutil.rmtree(self._extracted)

        self._extracted = None

    @classmethod
    def _inner_uid_gid(cls, target: Path) -> tuple[int, int]:
        """Return the uid and gid of the file or directory."""
        completed = cls._run_unshare_command(
            ["stat", "--format=%u:%g", str(target)],
            check=True,
            text=True,
        )

        uid, gid = completed.stdout.strip("\n").split(":")
        return int(uid), int(gid)

    def reboot(self) -> None:
        """Reboot the environment (noop for unshare)."""
        if self._extracted is None:
            raise InstanceNotRunning(
                "UnshareInstance.start() must be called before rebooting"
            )

    def file_push(self, source: Path, target: PurePath) -> None:
        """Copy a file into the instance."""
        target_parent_directory = self._root / target.parent.relative_to("/")

        uid_inner_file, gid_inner_file = self._inner_uid_gid(
            target_parent_directory
        )

        inner_target = shlex.quote(str(self._root / target.relative_to("/")))

        self._run_unshare_command(
            [
                f"--setuid={uid_inner_file}",
                f"--setgid={gid_inner_file}",
                "sh",
                "-c",
                f"cat > {inner_target}",
            ],
            stdin_path=source,
            check=True,
        )

    def file_pull(self, source: PurePath, target: Path) -> None:
        """Copy a file out of the instance."""
        self._run_unshare_command(
            [
                "--setuid=0",
                "--setgid=0",
                "--map-root-user",
                "cp",
                "--no-preserve=ownership,mode",
                str(self._root / source.relative_to("/")),
                str(target),
            ],
            check=True,
        )

    @overload
    def run(
        self, *args: list[str], text: Literal[True], **kwargs
    ) -> CompletedProcess[str]: ...

    @overload
    def run(
        self,
        *args: list[str],
        text: Union[Literal[False], None] = None,
        **kwargs,
    ) -> CompletedProcess[bytes]: ...

    def run(self, *args: list[str], **kwargs) -> CompletedProcess[AnyStr]:
        """
        Run a command (as root) in the instance.

        Arguments behave as if passed to `subprocess.run`.
        """
        root = shlex.quote(str(self._root))
        args_quoted = shlex.join(*args)
        shell_cmd = (
            f"mount --rbind /dev {root}/dev && "
            f"exec /usr/sbin/chroot {root} {args_quoted}"
        )
        return self._run_unshare_command(
            [
                "--setuid=0",
                "--setgid=0",
                "--kill-child",
                "--pid",
                "--mount",
                f"--mount-proc={root}/proc",
                "sh",
                "-c",
                shell_cmd,
            ],
            **kwargs,
        )

    @overload
    @classmethod
    def _run_unshare_command(
        cls,
        args: list[str],
        *,
        stdin_path: Optional[Path] = None,
        text: Literal[True],
        **kwargs,
    ) -> CompletedProcess[str]: ...

    @overload
    @classmethod
    def _run_unshare_command(
        cls,
        args: list[str],
        *,
        stdin_path: Optional[Path] = None,
        text: Union[Literal[False], None] = None,
        **kwargs,
    ) -> CompletedProcess[bytes]: ...

    @classmethod
    def _run_unshare_command(
        cls,
        args: list[str],
        *,
        stdin_path: Optional[Path] = None,
        **kwargs,
    ) -> CompletedProcess[AnyStr]:
        """
        Run args in unshare.

        Use the class _unshare_command (for "unshare") and the class default
        arguments.
        """
        cmd = [cls.unshare_command] + cls._unshare_default_args + args

        extra_kwargs: dict[str, Any] = {
            "stderr": subprocess.PIPE,
            "stdout": subprocess.PIPE,
        }
        with ExitStack() as stack:
            if stdin_path is not None:
                extra_kwargs["stdin"] = stack.enter_context(
                    stdin_path.open("rb")
                )
            return subprocess.run(cmd, **kwargs, **extra_kwargs)

        assert False, "unreachable"  # pragma: no cover
