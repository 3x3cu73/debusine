# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the UnshareExecutor class."""
import shlex
import stat
from datetime import datetime
from pathlib import Path, PurePath
from subprocess import CompletedProcess
from typing import Any
from unittest import TestCase, mock
from unittest.mock import MagicMock, call

from debusine.client.debusine import Debusine
from debusine.client.models import ArtifactResponse
from debusine.tasks.executors.base import (
    ImageNotDownloadedError,
    InstanceNotRunning,
    InstanceRunning,
)
from debusine.tasks.executors.unshare import (
    UnshareExecutor,
    UnshareInstance,
)
from debusine.tasks.tests.helper_mixin import TaskHelperMixin
from debusine.test import TestHelpersMixin


class UnshareExecutorTests(TestHelpersMixin, TaskHelperMixin, TestCase):
    """Unit tests for UnshareExecutor."""

    def setUp(self):
        """Mock the Debusine API for tests."""
        self.debusine_api = MagicMock(spec=Debusine)
        self.image_artifact = self.mock_image_download(self.debusine_api)

        self.executor = UnshareExecutor(self.debusine_api, 42)

    def test_backend_name(self):
        """Test that the backend_name attribute was set."""
        self.assertEqual(UnshareExecutor.backend_name, "unshare")

    def test_available(self):
        """Test that available() returns True if unshare is available."""
        self.mock_is_command_available({"unshare": True})
        self.assertTrue(UnshareExecutor.available())

    def test_available_no_unshare(self):
        """Test that available() returns False if unshare is not available."""
        self.mock_is_command_available({"unshare": False})
        self.assertFalse(UnshareExecutor.available())

    def test_instantiation_fetches_artifact(self):
        """Test that instantiating UnshareExecutor fetches the artifact."""
        self.assertEqual(self.executor.system_image, self.image_artifact)

    def test_download_image(self):
        """Test that download_image calls ImageCache.download_image."""
        response = self.executor.download_image()
        expected_path = self.image_cache_path / "42/system.tar.xz"
        self.assertEqual(self.executor._local_path, expected_path)
        self.assertEqual(response, str(expected_path))

    def test_image_name(self):
        """Test that image_name returns the previously downloaded image path."""
        self.executor.download_image()
        response = self.executor.image_name()
        expected_path = self.image_cache_path / "42/system.tar.xz"
        self.assertEqual(response, str(expected_path))

    def test_image_name_not_downloaded(self):
        """Test that image_name fails if there is no name."""
        self.assertRaises(ImageNotDownloadedError, self.executor.image_name)

    def test_autopkgtest_virt_args(self):
        """Test that autopkgtest_virt_args returns sane arguments."""
        self.executor._local_path = Path("/not/used/path/system.tar.xz")
        self.assertEqual(
            self.executor.autopkgtest_virt_args(),
            [
                "--arch",
                "amd64",
                "--release",
                "bookworm",
                "--tarball",
                str(self.executor._local_path),
            ],
        )

    def test_autopkgtest_virt_args_before_download(self):
        """Test that autopkgtest_virt_args requires download."""
        self.assertRaises(
            ImageNotDownloadedError, self.executor.autopkgtest_virt_args
        )

    def test_sbuild_args_before_download(self):
        """Test that sbuild_args requires download."""
        self.assertRaises(ImageNotDownloadedError, self.executor.sbuild_args)

    def test_sbuild_args(self):
        """Test that sbuild_args returns sane arguments."""
        self.executor._local_path = Path("/not/used/path/system.tar.xz")
        codename = "bookworm"
        data = {"codename": codename}
        self.executor.system_image = ArtifactResponse(
            id=4,
            workspace="System",
            category="debian:system-image",
            created_at=datetime.now(),
            download_tar_gz_url="https://example.com/42",
            files_to_upload=[],
            data=data,
        )

        self.assertEqual(
            self.executor.sbuild_args(),
            [
                "--chroot-mode=unshare",
                f"--chroot={self.executor._local_path}",
                f"--dist={codename}",
            ],
        )

    def test_executor_instantiates_unshare(self):
        """Test that executor() supports unshare."""
        self.assertIsInstance(self.executor, UnshareExecutor)

    def test_create(self):
        """Test create() return UnshareInstance instance."""
        self.executor._local_path = self.create_temporary_file()
        unshare_instance = self.executor.create()

        self.assertIsInstance(unshare_instance, UnshareInstance)

        self.assertEqual(unshare_instance._image, self.executor._local_path)

    def test_create_raise_runtime_error(self):
        """Test create() raise InstanceNotRunning: _local_path is None."""
        msg_starts_with = r"^UnshareExecutor\.download_image\(\) should have"
        with self.assertRaisesRegex(InstanceNotRunning, msg_starts_with):
            self.executor.create()


class UnshareInstanceTests(TestHelpersMixin, TestCase):
    """Tests for UnshareInstance class."""

    def setUp(self):
        """Initialize test."""
        self.image_file = self.create_temporary_file()

        self.instance = UnshareInstance(self.image_file)

        (
            self.run_unshare_command_patcher,
            self.run_unshare_command_mocked,
        ) = self.patch_run_unshare_command()

    def patch_run_unshare_command(self) -> tuple[Any, MagicMock]:
        """Patch _run_share_cmd() and return its patcher and mock."""
        patcher = mock.patch(
            "debusine.tasks.executors.unshare."
            "UnshareInstance._run_unshare_command"
        )
        mocked = patcher.start()

        self.addCleanup(patcher.stop)
        return patcher, mocked

    def test_start(self):
        """start() uncompress the image."""
        _, run_unshare_command_mocked = self.patch_run_unshare_command()

        self.instance.start()

        self.assertEqual(
            stat.S_IMODE(self.instance._extracted.stat().st_mode), 0o755
        )

        root = str(self.instance._root)

        expected_calls = [
            call(["--map-root-user", "chown", "1:1", root]),
            call(
                [
                    "--setuid=0",
                    "--setgid=0",
                    "tar",
                    "-C",
                    root,
                    "--xz",
                    "-x",
                ],
                stdin_path=self.instance._image,
            ),
        ]
        run_unshare_command_mocked.assert_has_calls(expected_calls)

    def test_start_raise_instance_running(self):
        """start() is called but was already started: raise InstanceRunning."""
        self.instance._extracted = self.create_temporary_directory()

        with self.assertRaisesRegex(
            InstanceRunning, "^Cannot start a started instance$"
        ):
            self.instance.start()

    def test_stop(self):
        """stop() delete the contents using unshare."""
        self.instance.start()

        extracted = self.instance._extracted
        root = self.instance._root

        self.instance.stop()

        self.run_unshare_command_mocked.assert_called_with(
            ["--map-root-user", "rm", "-rf", str(root)]
        )

        self.assertIsNone(self.instance._extracted)
        self.assertFalse(extracted.exists())

    def test_stop_raise_instance_not_running(self):
        """stop() raise InstanceNotRunning: instance not running."""
        msg = r"^stop\(\) cannot stop an stopped instance$"
        with self.assertRaisesRegex(InstanceNotRunning, msg):
            self.instance.stop()

    def test_reboot(self):
        """reboot() is noop for a running instance."""
        self.instance.start()
        self.instance.reboot()

    def test_reboot_instance_not_running(self):
        """reboot() fails if the instance isn't running."""
        msg = r"^UnshareInstance\.start\(\) must be called before rebooting$"
        with self.assertRaisesRegex(InstanceNotRunning, msg):
            self.instance.reboot()

    def test_file_push(self):
        """file_push() call _run_unshare_command."""
        self.instance.start()
        source = self.create_temporary_file()

        uid = str(0)
        gid = str(101)
        self.run_unshare_command_mocked.side_effect = [
            CompletedProcess(stdout=f"{uid}:{gid}", args=[], returncode=0),
            CompletedProcess(args=[], returncode=0),
        ]

        target = PurePath("/tmp/some_file.txt")

        inner_file = self.instance._root / target.relative_to("/")

        inner_parent_directory = inner_file.parent
        inner_parent_directory.mkdir(parents=True)

        self.instance.file_push(source, target)

        expected_args = [
            f"--setuid={uid}",
            f"--setgid={gid}",
            "sh",
            "-c",
            f"cat > {inner_file}",
        ]

        self.run_unshare_command_mocked.assert_called_with(
            expected_args, stdin_path=source, check=True
        )

    def test_file_pull(self):
        """file_pull() copies the file."""
        self.instance.start()

        source = PurePath("/etc/hosts")
        target = self.create_temporary_file()

        self.instance.file_pull(source, target)

        self.run_unshare_command_mocked.assert_called_with(
            [
                "--setuid=0",
                "--setgid=0",
                "--map-root-user",
                "cp",
                "--no-preserve=ownership,mode",
                str(self.instance._root / source.relative_to("/")),
                str(target),
            ],
            check=True,
        )

    def test_run(self):
        """run(): call _run_unshare_command and return its return value."""
        self.instance.start()
        cmd = ["lintian", "--info"]
        actual = self.instance.run(cmd)
        root = shlex.quote(str(self.instance._root))
        self.run_unshare_command_mocked.assert_called_with(
            [
                "--setuid=0",
                "--setgid=0",
                "--kill-child",
                "--pid",
                "--mount",
                f"--mount-proc={self.instance._root}/proc",
                "sh",
                "-c",
                f"mount --rbind /dev {root}/dev && "
                f"exec /usr/sbin/chroot {root} {' '.join(cmd)}",
            ]
        )

        self.assertEqual(actual, self.run_unshare_command_mocked.return_value)

    def patch_unshare_command_args(self, command: str, args: list[str]):
        """Patch UnshareExecutor._unshare_command and _unshare_default_args."""
        unshare_command = mock.patch(
            "debusine.tasks.executors.unshare."
            "UnshareInstance.unshare_command",
            new=command,
        )
        unshare_command.start()
        self.addCleanup(unshare_command.stop)

        unshare_default_args = mock.patch(
            "debusine.tasks.executors.unshare."
            "UnshareInstance._unshare_default_args",
            new=args,
        )
        unshare_default_args.start()
        self.addCleanup(unshare_default_args.stop)

    def test_run_unshare_command(self):
        """run_unshare_command() runs a command, output is as expected."""
        self.run_unshare_command_patcher.stop()
        self.patch_unshare_command_args("echo", ["-n"])

        output = "test"
        completed = UnshareInstance._run_unshare_command([output], text=True)

        self.assertEqual(completed.stdout, output)
        self.assertEqual(completed.returncode, 0)

    def test_run_unshare_command_with_stdin(self):
        """run_unshare_command() runs a command passing a file to stdin."""
        self.run_unshare_command_patcher.stop()
        contents = b"testing stdin"
        file = self.create_temporary_file(contents=contents)

        self.patch_unshare_command_args("cat", [])

        completed = UnshareInstance._run_unshare_command([], stdin_path=file)

        self.assertEqual(completed.stdout, contents)

    def test_root(self):
        """_root property returns self._extracted / root."""
        self.instance._extracted = self.create_temporary_directory()

        self.assertEqual(self.instance._root, self.instance._extracted / "root")

    def test_root_raise_runtime_error(self):
        """_root property returns self._extracted / root."""
        msg_starts_with = (
            r"^UnshareInstance.start\(\) must be called before using _root$"
        )
        with self.assertRaisesRegex(InstanceNotRunning, msg_starts_with):
            self.assertEqual(
                self.instance._root, self.instance._extracted / "root"
            )
