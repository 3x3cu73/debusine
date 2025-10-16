# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine command line interface, collection management commands."""

import argparse
import sys
from collections.abc import Iterable

import rich
import rich.json
from rich.table import Table

from debusine.client.commands.base import DebusineCommand
from debusine.client.models import (
    CollectionData,
    model_to_json_serializable_dict,
)


class List(DebusineCommand, group="collection"):
    """List collections in a workspace."""

    @staticmethod
    def isatty() -> bool:
        """Check if output goes to a tty."""
        return sys.stdout.isatty()

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        parser.add_argument("workspace", type=str, help="workspace name")

    def _list_yaml(self, collections: Iterable[CollectionData]) -> None:
        """Print the list as YAML."""
        self._print_yaml(
            [model_to_json_serializable_dict(c) for c in collections]
        )

    def _list_table(self, collections: Iterable[CollectionData]) -> None:
        """Print the list as a table."""
        table = Table(box=rich.box.MINIMAL_DOUBLE_HEAD)
        table.add_column("ID")
        table.add_column("Name")
        table.add_column("Category")
        table.add_column("Retention (history)")
        table.add_column("Retention (metadata)")
        table.add_column("Data")
        for collection in collections:
            url = self.debusine.webui_url(
                f"/{self.args.workspace}/collection"
                f"/{collection.category}/{collection.name}"
            )

            table.add_row(
                f"[link={url}]{collection.id}[/]",
                f"[link={url}]{collection.name}[/]",
                collection.category,
                (
                    str(period)
                    if (period := collection.full_history_retention_period)
                    is not None
                    else "unlimited"
                ),
                (
                    str(period)
                    if (period := collection.metadata_only_retention_period)
                    is not None
                    else "unlimited"
                ),
                (
                    rich.json.JSON.from_data(collection.data)
                    if collection.data
                    else None
                ),
            )
        rich.print(table)

    def run(self) -> None:
        """Run the command."""
        if self.isatty():
            do_list = self._list_table
        else:
            do_list = self._list_yaml
        with self._api_call_or_fail():
            collections = self.debusine.collection_iter(self.args.workspace)
            do_list(collections)


class Show(DebusineCommand, group="collection"):
    """Show an existing collection."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        parser.add_argument("workspace", type=str, help="workspace name")
        parser.add_argument("category", type=str, help="collection category")
        parser.add_argument(
            "name", type=str, default="_", help="collection name"
        )

    def run(self) -> None:
        """Run the command."""
        with self._api_call_or_fail():
            collection = self.debusine.get_collection(
                self.args.workspace, self.args.category, self.args.name
            )
        self._print_yaml(model_to_json_serializable_dict(collection))


def retention_period(value: str) -> int | str:
    """Validate a retention period from the command line."""
    if value.isdigit():
        return int(value)
    elif value == "-":
        return "-"
    else:
        raise argparse.ArgumentError(
            argument=None, message="retention period must be a number or '-'"
        )


class Manage(DebusineCommand, group="collection"):
    """Configure an existing collection."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        parser.add_argument("workspace", type=str, help="workspace name")
        parser.add_argument("category", type=str, help="collection category")
        parser.add_argument(
            "name", type=str, default="_", help="collection name"
        )
        parser.add_argument("--rename", type=str, help="rename collection")
        parser.add_argument(
            "--full-history-retention-period",
            type=retention_period,
            help="set full history retention period (in days)."
            " Use a dash ('-') to unset",
        )
        parser.add_argument(
            "--metadata-only-retention-period",
            type=retention_period,
            help="set metadata only retention period (in days)."
            " Use a dash ('-') to unset",
        )
        parser.add_argument(
            "--data",
            type=argparse.FileType("r"),
            help="File path (or - for stdin) to read the data "
            "for the collection. YAML format. Defaults to stdin.",
            default=None,
        )

    def run(self) -> None:
        """Run the command."""
        with self._api_call_or_fail():
            collection = self.debusine.get_collection(
                self.args.workspace, self.args.category, self.args.name
            )

        if (name := self.args.rename) is not None:
            collection.name = name

        if (period := self.args.full_history_retention_period) is not None:
            if period == "-":
                collection.full_history_retention_period = None
            else:
                collection.full_history_retention_period = int(period)

        if (period := self.args.metadata_only_retention_period) is not None:
            if period == "-":
                collection.metadata_only_retention_period = None
            else:
                collection.metadata_only_retention_period = int(period)

        if self.args.data is not None:
            data = self.args.data.read()
            self.args.data.close()
            if self.args.data == sys.stdin:
                print("---")  # avoid confusion between input and output
            collection.data = self._parse_yaml_data(data)

        with self._api_call_or_fail():
            collection = self.debusine.update_collection(
                self.args.workspace, collection
            )

        self._print_yaml(model_to_json_serializable_dict(collection))
