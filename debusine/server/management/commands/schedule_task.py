# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine-admin command to schedule tasks."""

from django.core.management.base import BaseCommand

from debusine.db.models import WorkRequest


class Command(BaseCommand):
    """Command to schedule tasks"""

    def add_arguments(self, parser):
        """Add CLI arguments for the schedule_task command."""
        parser.add_argument("task_name", help="Name of the task to schedule")

    def handle(self, *args, **options):
        """Register the work request in the database"""
        WorkRequest.objects.create(task_name=options['task_name'])
