# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the management command delete_file_store."""

from django.core.management import CommandError
from django.test import override_settings

from debusine.db.models import File, FileStore, Scope
from debusine.django.management.tests import call_command
from debusine.test.django import TestCase


@override_settings(LANGUAGE_CODE="en-us")
class DeleteFileStoreCommandTests(TestCase):
    """Tests for the delete_file_store command."""

    def create_memory_file_store(self, *, name: str) -> FileStore:
        """Create a MEMORY file store."""
        return FileStore.objects.create(
            name=name,
            backend=FileStore.BackendChoices.MEMORY,
            configuration={"name": name},
        )

    def test_delete_missing_file_store(self) -> None:
        """File store does not exist."""
        with self.assertRaisesRegex(
            CommandError, r"^File store 'nonexistent' does not exist"
        ) as exc:
            call_command("delete_file_store", "nonexistent")

        self.assertEqual(exc.exception.returncode, 3)

    def test_delete_with_files(self) -> None:
        """A file store with files cannot be deleted without --force."""
        name = "test"
        file_store = self.create_memory_file_store(name=name)
        file_backend = file_store.get_backend_object()
        for contents in (b"abc", b"def", b"ghi"):
            self.playground.create_file_in_backend(file_backend, contents)

        with self.assertRaisesRegex(
            CommandError,
            fr"File store {name!r} still contains 3 files; drain it first",
        ) as exc:
            call_command("delete_file_store", name)

        self.assertEqual(exc.exception.returncode, 3)

    def test_delete_with_files_and_force(self) -> None:
        """A file store with files can be deleted with --force."""
        name = "test"
        file_store = self.create_memory_file_store(name=name)
        file_backend = file_store.get_backend_object()
        files = [
            self.playground.create_file_in_backend(file_backend, contents)
            for contents in (b"abc", b"def", b"ghi")
        ]

        call_command("delete_file_store", "--force", name)
        self.assertQuerySetEqual(FileStore.objects.filter(name=name), [])
        # The previously-related files still exist.
        self.assertQuerySetEqual(
            File.objects.filter(pk__in=[file.pk for file in files]),
            files,
            ordered=False,
        )

    def test_delete_with_scopes(self) -> None:
        """A file store with scopes cannot be deleted without --force."""
        name = "test"
        file_store = self.create_memory_file_store(name=name)
        for scope_name in ("scope1", "scope2"):
            file_store.scopes.add(
                self.playground.get_or_create_scope(scope_name)
            )

        with self.assertRaisesRegex(
            CommandError,
            fr"File store {name!r} is still used by 2 scopes; use "
            fr"'debusine-admin scope remove_file_store' first",
        ) as exc:
            call_command("delete_file_store", name)

        self.assertEqual(exc.exception.returncode, 3)

    def test_delete_with_scopes_and_force(self) -> None:
        """A file store with scopes can be deleted with --force."""
        name = "test"
        file_store = self.create_memory_file_store(name=name)
        for scope_name in ("scope1", "scope2"):
            file_store.scopes.add(
                self.playground.get_or_create_scope(scope_name)
            )

        call_command("delete_file_store", "--force", name)
        self.assertQuerySetEqual(FileStore.objects.filter(name=name), [])
        # The previously-related scopes still exist.
        self.assertEqual(
            Scope.objects.filter(name__in={"scope1", "scope2"}).count(), 2
        )

    def test_delete_without_scopes(self) -> None:
        """A file store without scopes can be deleted without --force."""
        name = "test"
        self.create_memory_file_store(name=name)

        call_command("delete_file_store", name)
        self.assertQuerySetEqual(FileStore.objects.filter(name=name), [])
