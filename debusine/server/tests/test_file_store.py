"""Tests for file stores."""
import hashlib
import logging
import tempfile
from pathlib import Path
from typing import Optional
from unittest import mock

from django.conf import settings
from django.test import TestCase

from debusine.db.models import File, FileInStore, FileStore
from debusine.db.tests.utils import _calculate_hash_from_data
from debusine.server.file_store.interface import FileStoreInterface
from debusine.server.file_store.local import LocalFileStore
from debusine.server.file_store.utils import (
    CALCULATE_HASH_CHUNK_SIZE,
    calculate_hash,
)
from debusine.test import TestHelpersMixin


class TemporaryFileMixin:
    """Mixin with functionality used by different storage tests."""

    def create_temporary_file(self, contents: bytes = b"test") -> Path:
        """
        Create a temporary file with contents. Schedule deletion.

        Return file path.
        """
        temp_file = tempfile.NamedTemporaryFile(
            delete=False,
            prefix='debusine-test_file_store_interface-',
            mode='wb',
        )

        temp_file_path = Path(temp_file.name)
        self.addCleanup(temp_file_path.unlink, missing_ok=True)

        temp_file.write(contents)
        temp_file.close()

        return temp_file_path

    def create_file_in_store(
        self,
        store: FileStoreInterface,
        contents: bytes = b"test",
        remove_file_from_store=True,
    ) -> File:
        """
        Create a temporary file and adds it in the store.

        :param store: file store to add the file in
        :param contents: contents of the file
        :param remove_file_from_store: schedule removing file from the store
        """
        temporary_file = self.create_temporary_file(contents)

        fileobj = store.add_file(temporary_file)

        if remove_file_from_store:
            self.addCleanup(store.remove_file, fileobj)

        return fileobj


class FileStoreUtilsTests(TemporaryFileMixin, TestCase):
    """Tests for the utils functions."""

    def test_calculate_hash_small_file(self):
        """calculate_hash return the correct sha256 for the file."""
        contents = b"debusine"
        sha256_expected = hashlib.sha256(contents).digest()

        temp_file_path = self.create_temporary_file(contents)

        self.assertEqual(
            calculate_hash(temp_file_path, "sha256"),
            sha256_expected,
        )

    def test_calculate_hash_big_file(self):
        """
        calculate_hash return the correct sha256 for a big file.

        A big file is a file bigger than CALCULATE-HASH_CHUNK_SIZE.
        """
        temporary_file = tempfile.NamedTemporaryFile(
            prefix="debusine-FileStoreUtilsTests-calculate_hash_big_file",
            delete=False,
        )
        self.addCleanup(Path(temporary_file.name).unlink)

        size_to_write = int(CALCULATE_HASH_CHUNK_SIZE * 2.5)

        contents = bytearray(size_to_write)
        temporary_file.write(contents)
        temporary_file.close()

        self.assertEqual(
            calculate_hash(temporary_file.name, "sha256"),
            hashlib.sha256(contents).digest(),
        )


class FakeFileStore(FileStoreInterface):
    """Fake file store to test methods in FileStoreInterface."""

    def __init__(self):
        """Initialize object."""
        super().__init__()

        self.store = FileStore.objects.create(
            name="Fake", backend="Fake", configuration={}
        )
        self.remove_file_calls = []

    def add_file(self, local_path, fileobj: Optional[File] = None) -> File:
        """Add file in the store."""
        fileobj = File.from_local_path(local_path)
        FileInStore.objects.get_or_create(
            store=self.store, file=fileobj, data={}
        )

        return fileobj

    def get_local_path(self, fileobj):  # noqa: U100
        """Return local path of fileobj."""
        return None

    def get_url(self, fileobj):
        """Return URL of fileobj."""
        raise NotImplementedError()

    def _remove_file(self, fileobj: File):
        # Ensure that the file is NOT in the DB before remove_file is called
        # The FileStoreInterface.remove_file should have removed it from the DB
        # before deleting the file from disk
        if FileInStore.objects.filter(store=self.store, file=fileobj).exists():
            raise RuntimeError(
                "Attempted to remove file from disk but still is referenced "
                "by the FileInStore model"
            )  # pragma: no cover

        self.remove_file_calls.append(fileobj)


class FileStoreInterfaceTests(TemporaryFileMixin, TestCase):
    """Tests for code of FileStoreInterface."""

    def setUp(self):
        """Initialize file store to be tested."""
        self.file_store = FakeFileStore()

    def test_remove_file_not_in_store(self):
        """
        remove_file() call _remove_file.

        Assert that when the file in disk is deleted from the store
        the fileobj model is not deleted yet. Debusine can have
        orphaned files in disk (not referenced by the DB) but must not have
        files in DB that don't exist in disk.
        """
        fileobj = File.objects.create(hash_digest=b"test", size=15)

        self.file_store.remove_file(fileobj)

        self.assertEqual(self.file_store.remove_file_calls, [fileobj])

    def test_remove_file_in_store(self):
        """remove_file() call _remove_file, delete file from FileInStore()."""
        fileobj = self.create_file_in_store(self.file_store)

        self.assertTrue(
            FileInStore.objects.filter(
                file=fileobj, store=self.file_store.store
            ).exists()
        )

        self.file_store.remove_file(fileobj)

        self.assertFalse(
            FileInStore.objects.filter(
                file=fileobj, store=self.file_store.store
            ).exists()
        )

    def test_get_stream_non_local(self):
        """get_stream without() local URL: NotImplemented."""
        file = File()

        with self.assertRaises(NotImplementedError):
            with self.file_store.get_stream(file):
                pass  # NotImplementedError is raised before


class LocalFileStoreTests(TemporaryFileMixin, TestHelpersMixin, TestCase):
    """Tests for LocalFileStore."""

    def setUp(self):
        """Initialize file store to be tested."""
        self.file_store = LocalFileStore(FileStore.objects.get(name="Default"))

    def test_init_set_base_directory_default(self):
        """Test LocalFileStore use setting's directory for Default store."""
        FileStore.objects.get(name="Default").delete()

        file_store = FileStore.objects.create(name="Default", configuration={})
        local_file_store = LocalFileStore(file_store)

        self.assertEqual(
            local_file_store._base_directory,
            Path(settings.DEBUSINE_STORE_DIRECTORY),
        )

    def test_init_set_base_directory_from_config(self):
        """Test LocalFileStore use the store's configuration base_directory."""
        directory = "/tmp"
        file_store = FileStore.objects.create(
            name="tmp", configuration={"base_directory": directory}
        )
        local_file_store = LocalFileStore(file_store)

        self.assertEqual(local_file_store._base_directory, Path(directory))

    def test_init_set_base_directory_raise_runtime_error(self):
        """
        Test LocalFileStore raise RuntimeError: no base_directory setting.

        Only the store named "Default" use the
        settings.DEBUSINE_STORE_DIRECTORY by default.
        """
        store_name = "temporary"
        file_store = FileStore.objects.create(name=store_name, configuration={})

        with self.assertRaisesRegex(
            RuntimeError,
            f'LocalFileStore {store_name} configuration requires '
            '"base_directory" setting',
        ):
            LocalFileStore(file_store)

    def test_init_base_directory(self):
        """
        Test LocalFileStore use base_directory from LocalStore configuration.

        Add a file into the store and check that the correct path was used.
        """
        local_store_directory = tempfile.TemporaryDirectory(
            prefix="debusine-localfilestoretests"
        )
        self.addCleanup(local_store_directory.cleanup)

        local_store = FileStore.objects.get(name="Default")
        local_store.configuration["base_directory"] = local_store_directory.name
        local_store.save()

        file_store = LocalFileStore(local_store)

        fileobj = self.create_file_in_store(
            file_store, remove_file_from_store=False
        )
        # No need to schedule deletion of the file because
        # the local_store_directory is cleaned up

        fileobj_path = file_store.get_local_path(fileobj)

        self.assertTrue(
            str(fileobj_path.parent).startswith(local_store_directory.name)
        )

    def test_get_local_path_for_added_file(self):
        """LocalFileStore.from_local_path return the already existing file."""
        temp_file_path = self.create_temporary_file()

        fileobj = File.from_local_path(temp_file_path)

        self.assertEqual(File.from_local_path(temp_file_path), fileobj)

    def test_get_local_path(self):
        """LocalFileStore.get_local_path for a file return the file path."""
        temp_file_path = self.create_temporary_file()

        hash_hex = File.calculate_hash(temp_file_path).hex()

        file = File.from_local_path(temp_file_path)

        self.assertEqual(
            self.file_store.get_local_path(file),
            Path(settings.DEBUSINE_STORE_DIRECTORY)
            / hash_hex[0:2]
            / hash_hex[2:4]
            / hash_hex[4:6]
            / f"{hash_hex}-{file.size}",
        )

    def test_get_url(self):
        """LocalFileStore.get_url return None."""
        fileobj = self.create_file_in_store(self.file_store)

        self.assertIsNone(self.file_store.get_url(fileobj))

    def test_add_file_from_local_path_reuse_fileobj(self):
        """LocalFileStore.add_file reuse the fileobj."""
        temp_file_path = self.create_temporary_file(b"This is a test")

        fileobj = File.from_local_path(temp_file_path)

        fileobj_before_id = fileobj.id

        added_fileobj = self.file_store.add_file(
            temp_file_path, fileobj=fileobj
        )

        self.assertEqual(added_fileobj.id, fileobj_before_id)
        self.assertTrue(
            FileInStore.objects.filter(
                store=self.file_store.store, file=added_fileobj
            ).exists()
        )

    def test_add_file_from_local_path_fileobj_size_do_not_match(self):
        """
        LocalFileStore.add_file with fileobj not reused: size mismatch.

        Exception is raised, file is not added in the store.
        """
        original_contents = b"This is a test"
        new_contents = b"Different content length"

        temp_file_path = self.create_temporary_file(original_contents)
        fileobj = File.from_local_path(temp_file_path)

        self.assertEqual(FileInStore.objects.count(), 0)

        with open(temp_file_path, "wb") as f:
            f.write(new_contents)

        expected_message = (
            "^add_file file size mismatch. Path: "
            f"{temp_file_path} Size in disk: {len(new_contents)} "
            f"fileobj.size: {len(original_contents)}$"
        )

        with self.assertRaisesRegex(ValueError, expected_message):
            self.file_store.add_file(temp_file_path, fileobj=fileobj)

        # No file was added in the File table
        self.assertEqual(File.objects.count(), 1)

        # No file was added in the FileInStore (wouldn't be possible
        # since no file was added anyway)
        self.assertEqual(FileInStore.objects.count(), 0)

    def test_add_file_from_local_path_fileobj(self):
        """LocalFileStore.add_file copy and return the file to the store."""
        mocked_fsync = self.patch_os_fsync()
        contents = b"this is a test2"
        temp_file_path = self.create_temporary_file(contents)

        # Create a file where the final file will be
        # This situation can happen if debusine copies a file into the
        # store but the database is not updated (e.g. server crash)
        # Debusine, at a later point, might copy a file into the store.
        # Let's test that the file is overwritten correctly
        fileobj_temp = File()
        fileobj_temp.hash = _calculate_hash_from_data(
            File._current_hash_algorithm, contents
        ).digest()
        fileobj_temp.size = len(contents)
        fileobj_temp_path = self.file_store.get_local_path(fileobj_temp)
        fileobj_temp_path.parent.mkdir(parents=True, exist_ok=True)
        f = open(fileobj_temp_path, "wb")

        # Writes the contents twice. To test that debusine will overwrite
        # the file
        f.write(contents * 2)

        f.close()
        self.addCleanup(fileobj_temp_path.unlink)

        # Add file in the store
        file = self.file_store.add_file(temp_file_path)

        # The fileobj returned has the expected size...
        self.assertEqual(file.size, len(contents))

        # ...and expected hash...
        self.assertEqual(
            file.hash_digest,
            _calculate_hash_from_data(
                File._current_hash_algorithm, contents
            ).digest(),
        )

        # The file has been properly copied
        file_in_store_hash = File.calculate_hash(
            self.file_store.get_local_path(file)
        )

        self.assertEqual(file.hash_digest, file_in_store_hash)
        self.assertTrue(
            FileInStore.objects.filter(
                store=self.file_store.store, file=file
            ).exists()
        )
        mocked_fsync.assert_called()

    def patch_shutil_copy_raise_filenotfound(self):
        """Patch shutil.copy: raise FileNotFoundError if called."""
        patcher = mock.patch("shutil.copy")
        mocked_copy = patcher.start()
        mocked_copy.side_effect = FileNotFoundError
        self.addCleanup(patcher.stop)

        return mocked_copy

    def test_add_file_from_local_path_file_cannot_be_copied(self):
        """LocalFileStore.add_file fail to copy file: no File is created."""
        temp_file_path = self.create_temporary_file()

        self.patch_shutil_copy_raise_filenotfound()

        try:
            self.file_store.add_file(temp_file_path)
        except FileNotFoundError:
            # shutil.copy() raised FileNotFoundError:
            # in production this could be any error: FileNotFoundError
            # because the file is gone when it tried to copy it, no space to
            # finish the copy, wrong permissions,
            # Only if the file is copied should then be referenced in the DB
            pass

        # The File in db was not created
        self.assertFalse(File.objects.all().exists())

    def test_add_file_for_an_added_file(self):
        """
        LocalFileStore.add_file add a file that is already in the store.

        Assert that shutil.copy is not called.
        """
        fileobj = self.create_file_in_store(self.file_store)

        mocked_copy = self.patch_shutil_copy_raise_filenotfound()

        # In this test we pretend to add the file from the store
        # into the store. Usually it would be from outside the store directory
        file_path = self.file_store.get_local_path(fileobj)

        self.assertEqual(self.file_store.add_file(file_path, fileobj), fileobj)
        mocked_copy.assert_not_called()

    def test_get_stream(self):
        """LocalFileStore.get_stream return a stream with the file contents."""
        contents = b"this is a test"
        file = self.create_file_in_store(self.file_store, contents)

        with self.file_store.get_stream(file) as f:
            self.assertEqual(f.read(), contents)

    def test_remove_file(self):
        """LocalFileStore._remove_file delete the file from the store."""
        file = self.create_file_in_store(
            self.file_store, remove_file_from_store=False
        )

        self.assertTrue(self.file_store.get_local_path(file).exists())

        self.file_store._remove_file(file)

        self.assertFalse(self.file_store.get_local_path(file).exists())

    def test_remove_file_did_not_exist(self):
        """
        LocalFileStore.remove_file try to delete a file that did not exist.

        This could happen if remove_file() was called concurrently.
        """
        file = self.create_file_in_store(self.file_store)
        self.file_store.get_local_path(file).unlink()

        self.file_store._remove_file(file)
        self.assertTrue(True)  # No exception was raised

    def patch_os_fsync(self):
        """Return mocked os.fsync."""
        patcher = mock.patch("os.fsync")
        mocked_fsync = patcher.start()
        self.addCleanup(patcher.stop)

        return mocked_fsync

    def test_sync_file(self):
        """LocalFileStore._sync_file sync the file and its directory."""
        mocked_fsync = self.patch_os_fsync()

        temporary_file = self.create_temporary_file()

        LocalFileStore._sync_file(temporary_file)

        # Called twice: one to os.fsync the file and again for the directory
        self.assertEqual(mocked_fsync.call_count, 2)

    def test_sync_file_does_not_exist(self):
        """LocalFileStore._sync_file log warning: file does not exist."""
        temporary_file = self.create_temporary_file()
        temporary_file.unlink()

        expected_message = f"Could not open {temporary_file} for flushing"

        with self.assertLogsContains(
            expected_message, logger="debusine", level=logging.DEBUG
        ):
            LocalFileStore._sync_file(temporary_file)
