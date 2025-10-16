# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the debusine Cli Collection commands."""

import sys
from functools import partial
from unittest import mock

import yaml

from debusine.artifacts.models import CollectionCategory
from debusine.client.commands.base import DebusineCommand
from debusine.client.commands.collections import List
from debusine.client.commands.tests.base import BaseCliTests
from debusine.client.models import (
    CollectionData,
    CollectionDataNew,
    model_to_json_serializable_dict,
)


class ListTests(BaseCliTests):
    """Tests for the :py:class:`collections.List` class."""

    def setUp(self) -> None:
        super().setUp()
        self.data = CollectionData(
            id=42,
            name="sid",
            category=CollectionCategory.SUITE,
            full_history_retention_period=7,
            metadata_only_retention_period=14,
            data={"test": 2},
        )

    def test_isatty(self) -> None:
        with mock.patch.object(sys.stdout, "isatty", return_value=True):
            self.assertTrue(List.isatty())
        with mock.patch.object(sys.stdout, "isatty", return_value=False):
            self.assertFalse(List.isatty())

    def test_list_yaml(self) -> None:
        command = self.create_command(["collection", "list", "workspace"])
        assert isinstance(command, DebusineCommand)
        with (
            mock.patch.object(command, "isatty", return_value=False),
            mock.patch.object(
                command.debusine, "collection_iter", return_value=[self.data]
            ) as collection_iter,
        ):
            stderr, stdout = self.capture_output(command.run)

        self.assertEqual(
            yaml.safe_load(stdout), [model_to_json_serializable_dict(self.data)]
        )
        self.assertEqual(stderr, "")
        collection_iter.assert_called_once_with("workspace")

    def test_list_table(self) -> None:
        command = self.create_command(["collection", "list", "workspace"])
        assert isinstance(command, DebusineCommand)

        with (
            mock.patch.object(command, "isatty", return_value=True),
            mock.patch(
                "debusine.client.commands.collections.Table",
                return_value=(table := mock.MagicMock()),
            ),
            mock.patch(
                "debusine.client.commands.collections.rich.print"
            ) as rich_print,
            mock.patch.object(
                command.debusine, "collection_iter", return_value=[self.data]
            ) as collection_iter,
        ):
            stderr, stdout = self.capture_output(command.run)

        self.assertEqual(stderr, "")
        self.assertEqual(stdout, "")
        collection_iter.assert_called_once_with("workspace")
        rich_print.assert_called_once()

        self.assertEqual(table.add_row.call_count, 1)
        url = (
            "https://debusine.debian.org/debian/workspace/"
            "collection/debian:suite/sid"
        )
        call = table.add_row.call_args_list[0]
        self.assertEqual(call.args[0], f"[link={url}]42[/]")
        self.assertEqual(call.args[1], f"[link={url}]sid[/]")
        self.assertEqual(call.args[2], "debian:suite")
        self.assertEqual(call.args[3], "7")
        self.assertEqual(call.args[4], "14")


class ShowTests(BaseCliTests):
    """Tests for the :py:class:`collections.Show` class."""

    def test_show(self) -> None:
        data = CollectionData(
            id=42,
            name="sid",
            category=CollectionCategory.SUITE,
            full_history_retention_period=7,
            metadata_only_retention_period=14,
            data={"test": 2},
        )

        command = self.create_command(
            ["collection", "show", "workspace", "category", "name"]
        )
        assert isinstance(command, DebusineCommand)
        with mock.patch.object(
            command.debusine, "get_collection", return_value=data
        ) as get_collection:
            stderr, stdout = self.capture_output(command.run)

        self.assertEqual(
            yaml.safe_load(stdout), model_to_json_serializable_dict(data)
        )
        self.assertEqual(stderr, "")
        get_collection.assert_called_once_with("workspace", "category", "name")


class CreateTests(BaseCliTests):
    """Tests for the :py:class:`collections.Create` class."""

    def setUp(self) -> None:
        """Set up the test case."""
        super().setUp()
        self.sent = CollectionDataNew(
            name="sid",
            category=CollectionCategory.SUITE,
            data={},
        )

    def assertCreates(self, *args: str) -> None:
        """Collection_create with the given arguments returns self.sample."""
        command = self.create_command(
            [
                "collection",
                "create",
                "workspace",
                CollectionCategory.SUITE,
                "sid",
                *args,
            ]
        )
        assert isinstance(command, DebusineCommand)

        created = CollectionData(id=42, **self.sent.dict())
        with mock.patch.object(
            command.debusine, "collection_create", return_value=created
        ) as collection_create:
            stderr, stdout = self.capture_output(command.run)

        collection_create.assert_called_once_with("workspace", self.sent)

        self.assertEqual(
            yaml.safe_load(stdout), model_to_json_serializable_dict(created)
        )
        self.assertEqual(stderr, "")

    def test_defaults(self) -> None:
        self.assertCreates()

    def test_set_full_history_retention_period(self) -> None:
        self.sent.full_history_retention_period = 1
        self.assertCreates("--full-history-retention-period=1")

    def test_unset_full_history_retention_period(self) -> None:
        self.sent.full_history_retention_period = None
        self.assertCreates("--full-history-retention-period=-")

    def test_set_metadata_only_retention_period(self) -> None:
        self.sent.metadata_only_retention_period = 1
        self.assertCreates("--metadata-only-retention-period=1")

    def test_unset_metadata_only_retention_period(self) -> None:
        self.sent.metadata_only_retention_period = None
        self.assertCreates("--metadata-only-retention-period=-")

    def test_set_data(self) -> None:
        infile = self.create_temporary_file()
        infile.write_text("{'test': 7}")
        self.sent.data = {"test": 7}
        self.assertCreates(f"--data={infile}")

    def test_set_data_stdin(self) -> None:
        mocked_sys_stdin_read = self.patch_sys_stdin_read()
        mocked_sys_stdin_read.return_value = "{'test': 7}"
        self.sent.data = {"test": 7}
        self.assertCreates("--data=-")

    def test_invalid_period(self) -> None:
        stderr, stdout = self.capture_output(
            partial(
                self.create_command,
                [
                    "collection",
                    "create",
                    "workspace",
                    "category",
                    "name",
                    "--full-history-retention-period=invalid",
                ],
            ),
            assert_system_exit_code=2,
        )
        self.assertRegex(
            stderr,
            r"error: retention period must be a number or '-'",
        )


class ManageTests(BaseCliTests):
    """Tests for the :py:class:`collections.Manage` class."""

    def setUp(self) -> None:
        """Set up the test case."""
        super().setUp()
        self.sample = CollectionData(
            id=42,
            name="sid",
            category=CollectionCategory.SUITE,
            full_history_retention_period=7,
            metadata_only_retention_period=14,
            data={"test": 2},
        )
        self.edited = self.sample.copy()

    def assertManages(self, *args: str) -> None:
        """Call update_collection with the given arguments match self.edited."""
        command = self.create_command(
            ["collection", "manage", "workspace", "category", "name", *args]
        )
        assert isinstance(command, DebusineCommand)

        with (
            mock.patch.object(
                command.debusine, "get_collection", return_value=self.sample
            ),
            mock.patch.object(
                command.debusine, "update_collection", return_value=self.edited
            ) as update_collection,
        ):
            stderr, stdout = self.capture_output(command.run)

        update_collection.assert_called_once_with("workspace", self.edited)

        self.assertEqual(
            yaml.safe_load(stdout), model_to_json_serializable_dict(self.edited)
        )
        self.assertEqual(stderr, "")

    def test_rename(self) -> None:
        self.edited.name = "renamed"
        self.assertManages("--rename=renamed")

    def test_set_full_history_retention_period(self) -> None:
        self.edited.full_history_retention_period = 1
        self.assertManages("--full-history-retention-period=1")

    def test_unset_full_history_retention_period(self) -> None:
        self.edited.full_history_retention_period = None
        self.assertManages("--full-history-retention-period=-")

    def test_set_metadata_only_retention_period(self) -> None:
        self.edited.metadata_only_retention_period = 1
        self.assertManages("--metadata-only-retention-period=1")

    def test_unset_metadata_only_retention_period(self) -> None:
        self.edited.metadata_only_retention_period = None
        self.assertManages("--metadata-only-retention-period=-")

    def test_set_data(self) -> None:
        infile = self.create_temporary_file()
        infile.write_text("{'test': 7}")
        self.edited.data = {"test": 7}
        self.assertManages(f"--data={infile}")

    def test_set_data_stdin(self) -> None:
        mocked_sys_stdin_read = self.patch_sys_stdin_read()
        mocked_sys_stdin_read.return_value = "{'test': 7}"
        self.edited.data = {"test": 7}
        self.assertManages("--data=-")

    def test_invalid_period(self) -> None:
        stderr, stdout = self.capture_output(
            partial(
                self.create_command,
                [
                    "collection",
                    "manage",
                    "workspace",
                    "category",
                    "name",
                    "--full-history-retention-period=invalid",
                ],
            ),
            assert_system_exit_code=2,
        )
        self.assertRegex(
            stderr,
            r"error: retention period must be a number or '-'",
        )
