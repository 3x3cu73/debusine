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
from collections.abc import Iterable
from typing import Any
from urllib.parse import quote

import rich
import rich.json
from rich.table import Table

from debusine.client.commands.base import (
    Command,
    ModelCommandMixin,
    WorkspaceCommandMixin,
)
from debusine.client.exceptions import DebusineError
from debusine.client.models import WorkflowTemplateData, WorkflowTemplateDataNew


class WorkflowTemplateCommand(
    ModelCommandMixin[WorkflowTemplateData],
    WorkspaceCommandMixin,
    Command,
    abc.ABC,
):
    """Common infrastructure for workflow template commands."""

    def _url(self, instance: WorkflowTemplateData) -> str:
        return self.debusine.webui_url(
            f"/{quote(self.workspace)}/workflow-template/"
            f"{quote(instance.name)}/"
        )

    def _list_rich(self, instances: Iterable[WorkflowTemplateData]) -> None:
        """Print the list as a table."""
        table = Table(box=rich.box.MINIMAL_DOUBLE_HEAD)
        table.add_column("ID")
        table.add_column("Name")
        table.add_column("Task name")
        table.add_column("Priority")
        table.add_column("Task data")
        for instance in instances:
            url = self._url(instance)
            table.add_row(
                f"{instance.id}",
                f"[link={url}]{instance.name}[/]",
                instance.task_name,
                str(instance.priority),
                (
                    rich.json.JSON.from_data(instance.task_data)
                    if instance.task_data
                    else None
                ),
            )
        rich.print(table)

    def _show_rich(self, instance: WorkflowTemplateData) -> None:
        """Show a collection for humans."""
        url = self._url(instance)
        table = Table(box=rich.box.SIMPLE, show_header=False)
        table.add_column("Name", justify="right")
        table.add_row("ID:", f"#{instance.id}")
        table.add_row("Name:", f"[link={url}]{instance.name}[/]")
        table.add_row("Task name:", instance.task_name)
        table.add_row("Priority:", str(instance.priority))
        table.add_row(
            "Task data:", rich.json.JSON.from_data(instance.task_data)
        )
        rich.print(table)


class InputBase(WorkflowTemplateCommand, abc.ABC):
    """Add arguments to input parts of a WorkflowTemplate."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument(
            "--data",
            type=argparse.FileType("r"),
            help="File path (or - for stdin) to read the data "
            "for the workflow template. YAML format. Defaults to stdin.",
            default=None,
        )
        parser.add_argument(
            "--priority",
            type=int,
            default=None,
            help="Base priority for work requests created from this template",
        )

    #: Priority set by the user
    new_priority: int | None
    #: Data set by the user
    new_data: dict[str, Any] | None

    def __init__(self, args: argparse.Namespace) -> None:
        """Populate new_priority and new_data."""
        super().__init__(args)

        self.new_priority = self.args.priority

        if self.args.data is not None:
            data = self.args.data.read()
            self.args.data.close()
            if self.args.data == sys.stdin:
                self.yaml_in_input = True
            self.new_data = self._parse_yaml_data(data)
        else:
            self.new_data = None


class CreateBase(InputBase, abc.ABC):
    """Base for both workflow template creation commands."""

    def run(self) -> None:
        """Run the command."""
        # Create defaults to reading from stdin when --data is not provided
        if self.new_data is None:
            self.yaml_in_input = True
            self.new_data = self._parse_yaml_data(sys.stdin.read())

        workflow_template = WorkflowTemplateDataNew(
            name=self.args.template_name,
            task_name=self.args.task_name,
            task_data=self.new_data or {},
            priority=self.new_priority or 0,
        )

        output: dict[str, Any]
        try:
            with self._api_call_or_fail():
                created = self.debusine.workflow_template_create(
                    self.workspace, workflow_template
                )
        except DebusineError as err:
            output = {"result": "failure", "error": err.asdict()}
        else:
            url = self.debusine.webui_url(
                f"/{self.workspace}/workflow-template/{created.name}/"
            )
            output = {
                "result": "success",
                "message": f"Workflow template registered: {url}",
                "workflow_template_id": created.id,
            }
        if self.yaml_in_input:
            print("---")  # avoid confusion between input and output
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


class List(WorkflowTemplateCommand, group="workflow-template"):
    """List workflow templates."""

    def run(self) -> None:
        """Run the command."""
        with self._api_call_or_fail():
            instances = self.debusine.workflow_template_iter(self.workspace)
            self.list(instances)


class Show(WorkflowTemplateCommand, group="workflow-template"):
    """Show an existing workflow template."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument(
            "name", type=str, default="_", help="workflow template name or id"
        )

    def run(self) -> None:
        """Run the command."""
        with self._api_call_or_fail():
            instance = self.debusine.workflow_template_get(
                self.workspace, self.args.name
            )
        self.show(instance)


class Manage(InputBase, group="workflow-template"):
    """Configure an existing collection."""

    @classmethod
    def configure(cls, parser: argparse.ArgumentParser) -> None:
        """Configure the ArgumentParser for this subcommand."""
        super().configure(parser)
        parser.add_argument(
            "name", type=str, default="_", help="workflow template name or id"
        )
        parser.add_argument("--rename", type=str, help="rename collection")

    def run(self) -> None:
        """Run the command."""
        with self._api_call_or_fail():
            instance = self.debusine.workflow_template_get(
                self.workspace, self.args.name
            )

        if self.new_priority is not None:
            instance.priority = self.new_priority
        if self.new_data is not None:
            instance.task_data = self.new_data
        if (name := self.args.rename) is not None:
            instance.name = name

        with self._api_call_or_fail():
            instance = self.debusine.workflow_template_update(
                self.workspace, instance
            )

        self.show(instance)
