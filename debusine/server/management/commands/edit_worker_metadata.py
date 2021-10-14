# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine-admin command to edit workers metadata."""
import os
import subprocess
import tempfile

from django.core.management.base import BaseCommand

import yaml

from debusine.db.models import Worker


class WorkerStaticMetadataEditor:
    """Edit Worker static metadata."""

    def __init__(self, worker, filename_to_set, stdout, stderr):
        """Initialize fields of WorkerStaticMetadataEditor."""
        self._worker = worker
        self._filename_to_set = filename_to_set
        self._stdout = stdout
        self._stderr = stderr

    def edit(self):
        """Edit the Worker's static_metadata."""
        if self._filename_to_set:
            metadata = self._read_yaml_file(self._filename_to_set, self._stderr)
            if metadata is None:
                raise SystemExit(4)
        else:
            metadata = self._edit_worker_metadata(
                self._worker.static_metadata, self._stdout, self._stderr
            )

        if metadata:
            self._worker.static_metadata = metadata
            self._worker.save()
            self._stdout.write(
                f'debusine: metadata set for {self._worker.name}'
            )

    def _read_yaml_file(self, yaml_path, stderr):
        """Read YAML file and returns it as dictionary."""
        try:
            with open(yaml_path) as yaml_file:
                try:
                    return yaml.safe_load(yaml_file)
                except (yaml.YAMLError, yaml.scanner.ScannerError) as e:
                    stderr.write(f'Invalid YAML: {e}')
                    return None
        except FileNotFoundError:
            stderr.write(f"Error: file not found: '{yaml_path}'\n")
            raise SystemExit(3)
        except OSError as e:
            stderr.write(
                f"Error: cannot open file '{yaml_path}'. Exception: {e}\n"
            )
            raise SystemExit(5)

    def _input(self):
        return input()

    def _edit_worker_metadata(self, metadata, stdout, stderr):
        temp_file = tempfile.NamedTemporaryFile(suffix='.yaml', delete=False)
        temp_file.close()

        while True:
            yaml_file = open(temp_file.name, 'w')
            yaml.safe_dump(data=metadata, stream=yaml_file)
            self._open_editor(yaml_file.name)

            try:
                metadata = self._read_yaml_file(yaml_file.name, stderr)
            except yaml.scanner.ScannerError:
                raise SystemExit(4)

            if metadata:
                os.unlink(temp_file.name)
                return metadata
            else:
                stderr.write('Error reading metadata.\n')
                stdout.write('Do you want to retry the same edit? (y/n)\n')
                answer = self._input()

                if answer != 'y':
                    stdout.write(f'debusine: edits left in {yaml_file.name}')
                    return None

    @staticmethod
    def _open_editor(file_path):
        try:
            # sensible-editor is in sensible-utils package
            subprocess.run(['sensible-editor', file_path])
        except FileNotFoundError:
            subprocess.run(['vi', file_path])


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
            raise SystemExit(2)

        worker_editor = WorkerStaticMetadataEditor(
            worker, options['set'], self.stdout, self.stderr
        )
        worker_editor.edit()
