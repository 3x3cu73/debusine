# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine command line interface, workflow management commands."""

import argparse
import sys
from typing import Any

from debusine.client.commands.base import Command, WorkspaceCommandMixin
from debusine.client.exceptions import DebusineError
from debusine.client.models import CreateWorkflowRequest


class Start(WorkspaceCommandMixin, Command, group="workflow"):
    """Start a workflow."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument(
            "template_name",
            type=str,
            help="Name of the workflow template"
            " used to instantiate the workflow",
        )
        parser.add_argument(
            "--data",
            type=argparse.FileType("r"),
            default="-",
            help=(
                "File path (or - for stdin) to read the data for the workflow. "
                "YAML format. Defaults to stdin."
            ),
        )

    def run(self) -> None:
        """Run the command."""
        data = self.args.data.read()
        self.args.data.close()
        if self.args.data == sys.stdin:
            print("---")  # avoid confusion between input and output
        parsed_task_data = self._parse_yaml_data(data)

        workflow = CreateWorkflowRequest(
            template_name=self.args.template_name,
            workspace=self.workspace,
            task_data=parsed_task_data,
        )

        output: dict[str, Any]
        try:
            with self._api_call_or_fail():
                workflow_created = self.debusine.workflow_create(workflow)
        except DebusineError as err:
            output = {"result": "failure", "error": err.asdict()}
        else:
            output = {
                "result": "success",
                "message": f"Workflow created: {workflow_created.url}",
                "workflow_id": workflow_created.id,
            }
        self._print_yaml(output)


class LegacyStart(
    Start, name="create-workflow", deprecated="see `workflow start`"
):
    """Create a workflow from a template."""
