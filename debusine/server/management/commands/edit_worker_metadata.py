# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine-admin command to edit workers metadata."""
import sys

from django.core.management.base import BaseCommand

import yaml

from debusine.db.models import Worker


def read_yaml_file(yaml_path, stderr):
    """Read YAML file and returns it as dictionary."""
    try:
        with open(yaml_path) as yaml_file:
            try:
                return yaml.safe_load(yaml_file)
            except yaml.YAMLError as e:
                stderr.write(f'Error: "{e}"\n')
                sys.exit(3)
    except FileNotFoundError:
        stderr.write(f'Error: file not found: "{yaml_path}"\n')
        sys.exit(2)
    except OSError as e:
        stderr.write(f"Error: cannot open file '{yaml_path}'. Exception: {e}\n")
        sys.exit(4)


class Command(BaseCommand):
    """Command to edit the metadata of a Worker."""

    requires_migrations_checks = True

    def add_arguments(self, parser):
        """Add CLI arguments for the edit_worker_metadata command."""
        parser.add_argument('--set', help='Filename with the metadata in YAML')
        parser.add_argument(
            'worker_name', help='Name of the worker to set the metadata'
        )

    def handle(self, *args, **options):
        """Edit the Worker based on the command options."""
        worker_name = options['worker_name']

        try:
            worker = Worker.objects.get(name=worker_name)
        except Worker.DoesNotExist:
            self.stderr.write(f'Error: cannot find worker "{worker_name}"')
            sys.exit(1)

        metadata = read_yaml_file(options['set'], self.stderr)

        if metadata:
            worker.static_metadata = metadata
            worker.save()
