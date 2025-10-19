# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine command line interface, collection management commands."""

import abc
import argparse
import sys
from collections.abc import Iterable

import rich
import rich.json
from rich.table import Table

from debusine.artifacts.models import CollectionCategory
from debusine.client.commands.base import DebusineCommand
from debusine.client.models import (
    CollectionData,
    CollectionDataNew,
    model_to_json_serializable_dict,
)


class CollectionCommand(DebusineCommand, abc.ABC):
    """Common infrastructure collection commands."""

    def __init__(self, args: argparse.Namespace) -> None:
        """Track if yaml is used in input, to visually split the output."""
        super().__init__(args)
        self.yaml_in_input: bool = False

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument("workspace", type=str, help="workspace name")

    @staticmethod
    def isatty() -> bool:
        """Check if output goes to a tty."""
        return sys.stdout.isatty()

    def markup_category(self, category: str | CollectionCategory) -> str:
        """Markup a collection category for rich."""
        if category != CollectionCategory.WORKFLOW_INTERNAL:
            category_url = self.debusine.webui_url(
                f"/{self.args.workspace}/collection/{category}/"
            )
            return f"[link={category_url}]{category}[/]"
        else:
            return category

    def _list_yaml(self, collections: Iterable[CollectionData]) -> None:
        """Print the list as YAML."""
        if self.yaml_in_input:
            print("---")  # avoid confusion between input and output
        self._print_yaml(
            [model_to_json_serializable_dict(c) for c in collections]
        )

    def _list_rich(self, collections: Iterable[CollectionData]) -> None:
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
                self.markup_category(collection.category),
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

    def list(self, collections: Iterable[CollectionData]) -> None:
        """Output a list of collections."""
        if self.isatty():
            self._list_rich(collections)
        else:
            self._list_yaml(collections)

    def _show_yaml(self, collection: CollectionData) -> None:
        """Show a collection in machine parsable YAML."""
        self._print_yaml(model_to_json_serializable_dict(collection))

    def _show_rich(self, collection: CollectionData) -> None:
        """Show a collection for humans."""
        url = self.debusine.webui_url(
            f"/{self.args.workspace}/collection"
            f"/{collection.category}/{collection.name}/"
        )
        table = Table(box=rich.box.SIMPLE, show_header=False)
        table.add_column("Name", justify="right")
        table.add_row("ID:", f"#{collection.id}")
        table.add_row("Name:", f"[link={url}]{collection.name}[/]")
        table.add_row("Category:", self.markup_category(collection.category))
        full = (
            f"{period} days"
            if (period := collection.full_history_retention_period) is not None
            else "unlimited"
        )
        meta = (
            f"{period} days"
            if (period := collection.metadata_only_retention_period) is not None
            else "unlimited"
        )
        table.add_row("Full history retention:", full)
        table.add_row("Metadata only retention:", meta)
        table.add_row("Data:", rich.json.JSON.from_data(collection.data))
        rich.print(table)

    def show(self, collection: CollectionData) -> None:
        """Output a list of collections."""
        if self.isatty():
            self._show_rich(collection)
        else:
            self._show_yaml(collection)


class List(CollectionCommand, DebusineCommand, group="collection"):
    """List collections in a workspace."""

    def run(self) -> None:
        """Run the command."""
        with self._api_call_or_fail():
            collections = self.debusine.collection_iter(self.args.workspace)
            self.list(collections)


class Show(CollectionCommand, DebusineCommand, group="collection"):
    """Show an existing collection."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument("category", type=str, help="collection category")
        parser.add_argument(
            "name", type=str, default="_", help="collection name"
        )

    def run(self) -> None:
        """Run the command."""
        with self._api_call_or_fail():
            collection = self.debusine.collection_get(
                self.args.workspace, self.args.category, self.args.name
            )
        self.show(collection)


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


class CollectionInput(CollectionCommand, abc.ABC):
    """Common code for commands that input data for collections."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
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

    def update_collection(self, collection: CollectionDataNew) -> None:
        """Update a collection record with data from command line arguments."""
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
                self.yaml_in_input = True
            collection.data = self._parse_yaml_data(data)


class Create(CollectionInput, group="collection"):
    """Create a new collection."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument("category", type=str, help="collection category")
        parser.add_argument(
            "name", type=str, default="_", help="collection name"
        )

    def run(self) -> None:
        """Run the command."""
        collection = CollectionDataNew(
            category=self.args.category, name=self.args.name, data={}
        )
        self.update_collection(collection)

        with self._api_call_or_fail():
            collection = self.debusine.collection_create(
                self.args.workspace, collection
            )

        self.show(collection)


class Manage(CollectionInput, group="collection"):
    """Configure an existing collection."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument("category", type=str, help="collection category")
        parser.add_argument(
            "name", type=str, default="_", help="collection name"
        )
        parser.add_argument("--rename", type=str, help="rename collection")

    def run(self) -> None:
        """Run the command."""
        with self._api_call_or_fail():
            collection = self.debusine.collection_get(
                self.args.workspace, self.args.category, self.args.name
            )
        self.update_collection(collection)

        if (name := self.args.rename) is not None:
            collection.name = name

        with self._api_call_or_fail():
            collection = self.debusine.collection_update(
                self.args.workspace, collection
            )

        self.show(collection)
