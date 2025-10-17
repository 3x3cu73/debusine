# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine command line interface, workflow template management commands."""

import abc
import argparse
import sys
from typing import Any

from debusine.client.commands.base import WorkspaceCommand
from debusine.client.exceptions import DebusineError
from debusine.client.models import WorkflowTemplateRequest


class CreateBase(WorkspaceCommand, abc.ABC):
    """Base for both workflow template creation commands."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument(
            "--data",
            type=argparse.FileType("r"),
            default="-",
            help=(
                "File path (or - for stdin) to read the data or the workflow "
                "template. YAML format. Defaults to stdin."
            ),
        )
        parser.add_argument(
            "--priority",
            type=int,
            default=0,
            help="Base priority for work requests created from this template",
        )

    def run(self) -> None:
        """Run the command."""
        data = self.args.data.read()
        self.args.data.close()
        if self.args.data == sys.stdin:
            print("---")  # avoid confusion between input and output
        parsed_task_data = self._parse_yaml_data(data)

        workflow_template = WorkflowTemplateRequest(
            name=self.args.template_name,
            task_name=self.args.task_name,
            workspace=self.workspace,
            task_data=parsed_task_data,
            priority=self.args.priority,
        )

        output: dict[str, Any]
        try:
            with self._api_call_or_fail():
                workflow_template_created = (
                    self.debusine.legacy_workflow_template_create(
                        workflow_template
                    )
                )
        except DebusineError as err:
            output = {"result": "failure", "error": err.asdict()}
        else:
            output = {
                "result": "success",
                "message": (
                    f"Workflow template registered: "
                    f"{workflow_template_created.url}"
                ),
                "workflow_template_id": workflow_template_created.id,
            }
        self._print_yaml(output)


class Create(CreateBase, group="workflow-template"):
    """Create a workflow template."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument(
            "task_name",
            type=str,
            help="Name of the workflow task that the template will use",
        )
        parser.add_argument(
            "template_name", type=str, help="Name of the new workflow template"
        )


class LegacyCreate(
    CreateBase,
    name="create-workflow-template",
    deprecated="see `workflow-template create`",
):
    """Create a workflow template."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument(
            "template_name", type=str, help="Name of the new workflow template"
        )
        parser.add_argument(
            "task_name",
            type=str,
            help="Name of the workflow task that the template will use",
        )
