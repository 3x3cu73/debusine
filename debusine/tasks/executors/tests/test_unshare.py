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
from pathlib import Path, PurePath
from shutil import rmtree
from subprocess import CompletedProcess
from typing import Any
from unittest import TestCase, mock
from unittest.mock import MagicMock, call

from debusine.client.debusine import Debusine
from debusine.tasks import Noop
from debusine.tasks.executors.base import (
    ImageNotDownloadedError,
    InstanceNotRunning,
    InstanceRunning,
    executor,
)
from debusine.tasks.executors.unshare import (
    UnshareExecutor,
    UnshareInstance,
)
from debusine.tasks.tests.helper_mixin import ExternalTaskHelperMixin
from debusine.test import TestHelpersMixin


class UnshareExecutorTests(
    TestHelpersMixin, ExternalTaskHelperMixin[Noop], TestCase
):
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

    def test_autopkgtest_virt_server(self):
        """Test that autopkgtest_virt_server returns unshare."""
        self.assertEqual(self.executor.autopkgtest_virt_server(), "unshare")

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

    def test_executor_instantiates_unshare(self):
        """Test that executor() supports unshare."""
        instance = executor(self.debusine_api, "unshare", 42)
        self.assertIsInstance(instance, UnshareExecutor)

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

    def tearDown(self):
        """Remove any unpacked instances during tests."""
        if self.instance._extracted:
            rmtree(self.instance._extracted)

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

        self.instance._image = MagicMock(spec=Path)

        self.instance.start()

        self.assertEqual(
            stat.S_IMODE(self.instance._extracted.stat().st_mode), 0o755
        )

        root = str(self.instance._root)

        image_file_open_context = self.instance._image.open(
            "rb"
        ).__enter__.return_value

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
                stdin=image_file_open_context,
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

    def test_mkdir_exists(self):
        """_mkdir() raise FileExistsError."""
        self.instance.start()

        target = PurePath("/some/directory")

        (self.instance._root / target.relative_to("/")).mkdir(parents=True)

        msg = rf'^Cannot create directory: "{target}" already exists$'
        self.assertRaisesRegex(
            FileExistsError, msg, self.instance._mkdir, target
        )

    def test_mkdir(self):
        """_mkdir() use run() as expected."""
        self.instance.start()

        uid = 0
        gid = 101

        target = PurePath("/etc/dir1/dir2/dir3/dir4")

        # the first directory that exist is /etc/dir1
        # It will do:
        # mkdir --parents /etc/dir1/dir2/dir3
        # chown -R uid:gid /etc/dir1/dir2 with "uid:gid" of "/etc/dir1"

        inner_uid_gid_side_effects = [
            FileNotFoundError,  # /etc/dir1/dir2/dir3
            FileNotFoundError,  # /etc/dir1/dir2
            (uid, gid),  # /etc/dir1
        ]

        with mock.patch.object(
            self.instance,
            "_inner_uid_gid",
            side_effect=inner_uid_gid_side_effects,
        ) as inner_uid_gid_mocked:
            with mock.patch.object(self.instance, "run") as run_mocked:
                self.instance._mkdir(target)

        run_expected_calls = [
            call(["mkdir", "--parents", str(target)], run_as_root=True),
            # /etc/dir1 is the first new subdirectory (based on the result
            # of the mocked calls _inner_uid_gid().
            call(
                [
                    "chown",
                    "-R",
                    f"{uid}:{gid}",
                    f"{self.instance._root}/etc/dir1",
                ],
                run_as_root=True,
            ),
        ]
        run_mocked.assert_has_calls(run_expected_calls)

        inner_uid_gid_expected_calls = [
            call(Path(f"{self.instance._root}/etc/dir1/dir2/dir3")),
            call(Path(f"{self.instance._root}/etc/dir1/dir2")),
            call(Path(f"{self.instance._root}/etc/dir1")),
        ]
        inner_uid_gid_mocked.assert_has_calls(inner_uid_gid_expected_calls)

    def test_inner_uid_gid_raise_file_not_found_error(self):
        """_inner_uid_gid() raise FileNotFoundError: run_unshare returned 1."""
        self.instance.start()
        target = PurePath("/etc/some-file")

        self.run_unshare_command_mocked.return_value = CompletedProcess(
            args=[], returncode=1
        )

        msg = fr'^File "{target}" does not exist in unshare chroot$'
        self.assertRaisesRegex(
            FileNotFoundError, msg, self.instance._inner_uid_gid, target
        )

    def test_file_push(self):
        """file_push() call _run_unshare_command."""
        self.instance.start()

        uid = 0
        gid = 101

        self.run_unshare_command_mocked.side_effect = [
            CompletedProcess(args=[], stdout=f"{uid}:{gid}", returncode=0),
            CompletedProcess(args=[], returncode=0),
        ]

        target = PurePath("/tmp/some_file.txt")

        inner_file = self.instance._root / target.relative_to("/")

        inner_parent_directory = inner_file.parent
        inner_parent_directory.mkdir(parents=True)

        source = MagicMock(spec=Path)
        source_open_context = source.open("rb").__enter__.return_value

        self.instance.file_push(source, target)

        expected_args = [
            f"--setuid={uid}",
            f"--setgid={gid}",
            "sh",
            "-c",
            f"cat > {inner_file}",
        ]

        self.run_unshare_command_mocked.assert_called_with(
            expected_args, stdin=source_open_context, check=True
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

    def test_directory_push(self):
        """directory_push create the directories and copies the files."""
        self.instance.start()

        source_directory = self.create_temporary_directory()
        (sub_directory := source_directory / "sub-directory").mkdir()
        (sub_directory / "sub-sub-directory").mkdir()

        (file1 := source_directory / "file1.txt").touch()
        (file2 := sub_directory / "file2.txt").touch()

        target = PurePath("/somewhere")

        with mock.patch.object(
            self.instance, "_mkdir", autospec=True
        ) as mkdir_mocked, mock.patch.object(
            self.instance, "file_push", autospec=True
        ) as file_push_mocked:
            self.instance.directory_push(source_directory, target)

            file_push_mocked.assert_has_calls(
                [
                    call(
                        file1,
                        PurePath("/somewhere/file1.txt"),
                    ),
                    call(
                        file2,
                        PurePath("/somewhere/sub-directory/file2.txt"),
                    ),
                ]
            )

        mkdir_mocked.assert_has_calls(
            [
                call(PurePath("/somewhere")),
                call(PurePath("/somewhere/sub-directory")),
                call(PurePath("/somewhere/sub-directory/sub-sub-directory")),
            ]
        )
        file_push_mocked.assert_has_calls(
            [
                call(
                    Path(source_directory / "file1.txt"),
                    PurePath("/somewhere/file1.txt"),
                ),
                call(
                    Path(source_directory / "sub-directory/file2.txt"),
                    PurePath("/somewhere/sub-directory/file2.txt"),
                ),
            ]
        )

    def test_run(self):
        """run(): call _run_unshare_command and return its return value."""
        self.instance.start()
        cmd = ["lintian", "--info"]
        actual = self.instance.run(cmd)
        root = shlex.quote(str(self.instance._root))
        self.run_unshare_command_mocked.assert_has_calls(
            [
                call(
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
                        f"exec /usr/sbin/chroot {root} sh -c "
                        "'id _debusine || /usr/sbin/useradd _debusine'",
                    ],
                    text=None,
                ),
                call(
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
                        f"exec /usr/sbin/chroot {root} "
                        f"/usr/sbin/runuser -u _debusine -- {' '.join(cmd)}",
                    ],
                    text=None,
                ),
            ],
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

    def test_run_unshare_command_with_stderr_stdout(self):
        """run_unshare_command() runs a command with stderr and stdout."""
        self.run_unshare_command_patcher.stop()

        self.patch_unshare_command_args("sh", ["-c"])

        stderr_contents = "hello stderr"
        stdout_contents = "hello stdout"

        stderr_file_path = self.create_temporary_file()
        stdout_file_path = self.create_temporary_file()

        with stderr_file_path.open("wb") as stderr_file:
            with stdout_file_path.open("wb") as stdout_file:
                UnshareInstance._run_unshare_command(
                    [
                        f"printf %s '{stderr_contents}' 1>&2; "
                        f"printf %s '{stdout_contents}'",
                    ],
                    stderr=stderr_file.fileno(),
                    stdout=stdout_file.fileno(),
                )

        self.assertEqual(stderr_file_path.read_text(), stderr_contents)
        self.assertEqual(stdout_file_path.read_text(), stdout_contents)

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
