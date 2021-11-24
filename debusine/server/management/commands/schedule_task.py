# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine-admin command to schedule tasks."""

import sys

from django.conf import settings
from django.core.management.base import BaseCommand

import yaml

from debusine.db.models import WorkRequest
from debusine.tasks import is_valid_task_name


class Command(BaseCommand):
    """Command to schedule tasks"""

    input_file = sys.stdin

    def add_arguments(self, parser):
        """Add CLI arguments for the schedule_task command."""
        parser.add_argument("task_name", help="Name of the task to schedule")

    def _print_yaml(self, **kwargs):
        # Dumping directly to self.stdout doesn't give the expected result
        output = yaml.safe_dump(kwargs)
        self.stdout.write(output)

    def handle(self, *args, **options):
        """Register the work request in the database"""
        fqdn = settings.DEBUSINE_FQDN
        task_name = options["task_name"]

        if not is_valid_task_name(task_name):
            message = f"Task {task_name} is not known by {fqdn}."
            self._print_yaml(result="failure", message=message)
            raise SystemExit(2)

        task_data = {}
        input_data = self.input_file.read()
        if input_data != '':
            try:
                task_data = yaml.safe_load(input_data)
            except yaml.YAMLError as exc:
                message = f"Input data is not valid YAML: {exc}"
                self._print_yaml(result="failure", message=message)
                raise SystemExit(3)

        w = WorkRequest.objects.create(task_name=task_name, task_data=task_data)
        self._print_yaml(
            result="success",
            message=f"Task registered on {fqdn} with task_id {w.id}.",
            task_id=w.id,
        )
