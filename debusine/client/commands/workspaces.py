# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine command line interface, workspace management commands."""

import argparse
from typing import Any

from debusine.client.commands.base import Command, WorkspaceCommandMixin
from debusine.client.exceptions import DebusineError
from debusine.client.models import WorkspaceInheritanceChain
from debusine.utils.input import YamlEditor


class Inheritance(WorkspaceCommandMixin, Command, group="workspace"):
    """Query and change the inheritance chain of a workspace."""

    def __init__(self, args: argparse.Namespace) -> None:
        """Handle workspace also as a (deprecated) positional argument."""
        super().__init__(args)
        # Override with the workspace given as positional argument, if present
        if self.args.workspace_arg:
            self.workspace = self.args.workspace_arg

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument("workspace_arg", nargs="?", help="workspace name")
        parser.add_argument(
            "--append",
            type=str,
            nargs="+",
            help="workspaces (id, 'name', or 'scope/name')"
            " to add to the end of the parent list",
        )
        parser.add_argument(
            "--prepend",
            type=str,
            nargs="+",
            help="workspaces (id, 'name', or 'scope/name')"
            " to add to the beginning of the parent list",
        )
        parser.add_argument(
            "--remove",
            type=str,
            nargs="+",
            help="workspaces (id, 'name', or 'scope/name')"
            " to remove from the parent list",
        )
        parser.add_argument(
            "--set",
            type=str,
            nargs="+",
            help="workspaces (id, 'name', or 'scope/name')"
            " that compose the new parent list",
        )
        parser.add_argument(
            "--edit",
            action="store_true",
            help="edit the parent list using $EDITOR",
        )

    def run(self) -> None:
        """Run the command."""
        workspace = self.workspace
        with self._api_call_or_fail():
            try:
                current = self.debusine.get_workspace_inheritance(workspace)
            except DebusineError as err:
                output = {"result": "failure", "error": err.asdict()}
                self._print_yaml(output)
                raise SystemExit(3)

        new: WorkspaceInheritanceChain = current
        if self.args.append:
            new = new + WorkspaceInheritanceChain.from_strings(self.args.append)
        if self.args.prepend:
            new = (
                WorkspaceInheritanceChain.from_strings(self.args.prepend) + new
            )
        if self.args.remove:
            new = new - WorkspaceInheritanceChain.from_strings(self.args.remove)
        if self.args.set:
            new = WorkspaceInheritanceChain.from_strings(self.args.set)
        if self.args.edit:
            editor: YamlEditor[list[Any]] = YamlEditor(
                new.dict()["chain"],
                help_text=[
                    "Here you can configure the inheritance"
                    f" of workspace '{workspace}'.",
                    "",
                    "This is a YAML list of dictionaries with"
                    " 'id/scope/workspace' keys.",
                    "Usually you specify the workspace,"
                    " and optionally the scope. The scope",
                    "is only required to refer to a workspace"
                    " outside of the current scope.",
                    "",
                    "For example:",
                    "",
                    "- workspace: base",
                    "- scope: some-other-scope",
                    "  workspace: foobar",
                ],
            )
            if editor.edit():
                new = WorkspaceInheritanceChain(chain=editor.value)

        if new != current:
            with self._api_call_or_fail():
                try:
                    current = self.debusine.set_workspace_inheritance(
                        workspace, chain=new
                    )
                except DebusineError as err:
                    output = {"result": "failure", "error": err.asdict()}
                    self._print_yaml(output)
                    raise SystemExit(3)

        self._print_yaml(current.dict())


class LegacyInheritance(
    Inheritance,
    name="workspace-inheritance",
    deprecated="see `workspace inheritance`",
):
    """Query and change the inheritance chain of a workspace."""
