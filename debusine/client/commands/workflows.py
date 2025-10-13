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

from debusine.client.commands.base import DebusineCommand
from debusine.client.exceptions import DebusineError
from debusine.client.models import CreateWorkflowRequest


class Create(DebusineCommand, group="workflow"):
    """Create a workflow from a template."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        parser.add_argument(
            "template_name", type=str, help="Workflow template name"
        )
        parser.add_argument("--workspace", type=str, help="Workspace name")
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

        self._create_workflow(
            template_name=self.args.template_name,
            workspace=self.args.workspace,
            task_data=data,
        )

    def _create_workflow(
        self,
        *,
        template_name: str,
        workspace: str | None,
        task_data: str,
    ) -> None:
        parsed_task_data = self._parse_yaml_data(task_data)

        workflow = CreateWorkflowRequest(
            template_name=template_name,
            workspace=workspace,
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


class LegacyCreate(
    Create, name="create-workflow", deprecated="see `workflow create`"
):
    """Create a workflow from a template."""
