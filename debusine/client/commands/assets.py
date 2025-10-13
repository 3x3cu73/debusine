# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine command line interface, asset management commands."""

import argparse
import sys

from debusine.assets import AssetCategory, asset_data_model
from debusine.client.commands.base import DebusineCommand
from debusine.client.exceptions import DebusineError
from debusine.client.models import model_to_json_serializable_list


class Create(DebusineCommand, group="asset"):
    """Create an asset."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        parser.add_argument(
            "category",
            type=AssetCategory,
            help="Category of asset",
        )
        parser.add_argument(
            "--workspace",
            type=str,
            required=True,
            help="Workspace for this asset",
        )
        parser.add_argument(
            "--data",
            type=argparse.FileType("r"),
            required=True,
            help="File path (or - for stdin) to read the data "
            "for the asset. YAML format",
        )

    def run(self) -> None:
        """Run the command."""
        data = self.args.data.read()
        self.args.data.close()
        if self.args.data == sys.stdin:
            print("---")  # avoid confusion between input and output

        self._create_asset(
            self.args.category,
            self.args.workspace,
            data,
        )

    def _create_asset(
        self,
        category: AssetCategory,
        workspace: str,
        data_yaml: str | None,
    ) -> None:
        data = self._parse_yaml_data(data_yaml)

        asset_data = asset_data_model(category, data)

        try:
            with self._api_call_or_fail():
                asset = self.debusine.asset_create(
                    category=category, data=asset_data, workspace=workspace
                )
        except DebusineError as err:
            output = {"result": "failure", "error": err.asdict()}
            self._print_yaml(output)
            raise SystemExit(3)
        else:
            # TODO: Ideally this would show a URL instead like everything
            # else, but assets don't have a web view at the moment.
            self._print_yaml(
                {
                    "result": "success",
                    "message": (
                        f"New asset created in {self.debusine.base_api_url} "
                        f"in workspace {asset.workspace} with id {asset.id}."
                    ),
                }
            )


class LegacyCreate(
    Create, name="create-asset", deprecated="see `asset create`"
):
    """Create an asset."""


class List(DebusineCommand, group="asset"):
    """List assets."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        parser.add_argument(
            "--id",
            metavar="ID",
            type=int,
            help="Show an individual asset by ID.",
        )
        parser.add_argument(
            "--workspace",
            metavar="NAME",
            type=str,
            help="List all assets in workspace.",
        )
        parser.add_argument(
            "--work-request",
            metavar="ID",
            type=int,
            help="List assets created by work request.",
        )

    def run(self) -> None:
        """Run the command."""
        self._list_assets(
            asset=self.args.id,
            workspace=self.args.workspace,
            work_request=self.args.work_request,
        )

    def _list_assets(
        self,
        asset: int | None,
        workspace: str | None,
        work_request: int | None,
    ) -> None:
        if asset is None and workspace is None and work_request is None:
            self._fail(
                "At least one of --id, --workspace, and --work-request must "
                "be specified."
            )
        try:
            with self._api_call_or_fail():
                assets = self.debusine.asset_list(
                    asset_id=asset,
                    work_request=work_request,
                    workspace=workspace,
                )
        except DebusineError as err:
            output = {"result": "failure", "error": err.asdict()}
            self._print_yaml(output)
            raise SystemExit(3)
        self._print_yaml(model_to_json_serializable_list(assets))


class LegacyList(List, name="list-assets", deprecated="see `asset list`"):
    """List assets."""
