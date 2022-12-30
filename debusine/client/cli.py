# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine command line interface."""

import argparse
import math
import signal
import sys
from pathlib import Path
from typing import List, Optional

import yaml
from yaml import YAMLError

from debusine.client import exceptions
from debusine.client.config import ConfigHandler
from debusine.client.debusine import Debusine
from debusine.client.exceptions import DebusineError
from debusine.client.models import ArtifactRequest, FileModel, WorkRequest


class Cli:
    """
    Entry point for the command line debusine client.

    Usage:
        main = Cli(sys.argv[1:]) # [1:] to exclude the script name
        main.execute()
    """

    def __init__(self, argv):
        """Initialize object."""
        self._argv = argv

    @staticmethod
    def _exit(signum, frame):  # noqa: U100
        raise SystemExit(0)

    def _parse_args(self):
        """Parse argv and store results in self.args."""
        parser = argparse.ArgumentParser(
            prog='debusine',
            description='Interacts with a debusine server.',
            formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        )

        parser.add_argument(
            '--server',
            help='Set server to be used (use configuration file default '
            'it not specified)',
        )

        parser.add_argument(
            '--config-file',
            default=ConfigHandler.DEFAULT_CONFIG_FILE_PATH,
            help='Config file path',
        )

        subparsers = parser.add_subparsers(
            help='Sub command', dest='sub-command', required=True
        )
        work_request_status = subparsers.add_parser(
            'work-request-status',
            help='Print the status of a work request',
        )
        work_request_status.add_argument(
            'work_request_id',
            type=int,
            help='Work request id to show the status',
        )

        create_work_request = subparsers.add_parser(
            'create-work-request',
            help='Create a work request and schedule the execution. '
            'Work request is read from stdin in YAML format',
        )
        create_work_request.add_argument(
            'task_name', type=str, help='Task name for the work request'
        )

        create_artifact = subparsers.add_parser(
            "create-artifact", help="Create an artifact"
        )
        create_artifact.add_argument(
            "category", type=str, help="Category of artifact"
        )
        create_artifact.add_argument(
            "--workspace", type=str, help="Workspace for this artifact"
        )
        create_artifact.add_argument(
            "--upload", nargs="+", help="Files to upload", default=[]
        )
        create_artifact.add_argument(
            "--upload-base-directory",
            type=str,
            default=None,
            help="Base directory for files with relative file path",
        )
        create_artifact.add_argument(
            "--data",
            type=argparse.FileType("r"),
            help="File path (or - for stdin) to read the data "
            "for the artifact. YAML format",
        )

        self.args = parser.parse_args(self._argv)

    def _build_debusine_object(self):
        """Return the debusine object matching the command line parameters."""
        configuration = ConfigHandler(
            server_name=self.args.server,
            config_file_path=self.args.config_file,
        )

        server_configuration = configuration.server_configuration()
        return Debusine(
            api_url=server_configuration['url'],
            api_token=server_configuration['token'],
        )

    def execute(self):
        """Execute the command requested by the user."""
        signal.signal(signal.SIGINT, self._exit)
        signal.signal(signal.SIGTERM, self._exit)

        self._parse_args()
        debusine = self._build_debusine_object()

        sub_command = getattr(self.args, 'sub-command')

        if sub_command == 'work-request-status':
            self._print_work_request_status(debusine, self.args.work_request_id)
        elif sub_command == 'create-work-request':
            data = sys.stdin.read()
            self._create_work_request(debusine, self.args.task_name, data)
        elif sub_command == "create-artifact":
            if self.args.data is not None:
                data = self.args.data.read()
                self.args.data.close()
            else:
                data = None

            self._create_artifact(
                debusine,
                self.args.category,
                self.args.workspace,
                self.args.upload,
                self.args.upload_base_directory,
                data,
            )
        else:  # pragma: no cover
            pass  # Can never be reached

    @staticmethod
    def _print_yaml(dictionary):
        """Print dictionary to stdout as yaml."""
        output = yaml.safe_dump(dictionary, sort_keys=False, width=math.inf)
        print(output, end="")

    @staticmethod
    def _fail(error, *, summary=None):
        print(error, file=sys.stderr)
        if summary is not None:
            print(summary, file=sys.stderr)
        raise SystemExit(3)

    def _print_work_request_status(self, debusine, work_request_id):
        """Print the task status for work_request_id."""
        result = self._api_call_or_fail(
            debusine.work_request_status, work_request_id
        )
        self._print_yaml(result.dict())

    def _create_work_request(self, debusine, task_name, task_data):
        work_request = WorkRequest()

        work_request.task_name = task_name

        try:
            work_request.task_data = yaml.safe_load(task_data)
        except YAMLError as err:
            self._fail(
                f"Error parsing YAML: {err}",
                summary="Work request not created. Fix the task data YAML.",
            )
        try:
            work_request_created = self._api_call_or_fail(
                debusine.work_request_create, work_request
            )
        except DebusineError as err:
            output = {"result": "failure", "error": err.asdict()}
        else:
            output = {
                'result': 'success',
                'message': f'Work request registered on {debusine.api_url} '
                f'with id {work_request_created.id}.',
                'work_request_id': work_request_created.id,
            }
        self._print_yaml(output)

    def _api_call_or_fail(self, method, *args, **kwargs):
        """
        Call method with args and kwargs.

        :raises: exceptions.NotFoundError: server returned 404.
        :raises: UnexpectedResponseError: e.g. invalid JSON.
        :raises: ClientConnectionError: e.g. cannot connect to the server.
        :raises: DebusineError (via method() call) when debusine server
          reports an error.
        """
        try:
            result = method(*args, **kwargs)
        except exceptions.NotFoundError as exc:
            self._fail(exc)
        except exceptions.UnexpectedResponseError as exc:
            self._fail(exc)
        except exceptions.ClientForbiddenError as server_error:
            self._fail(f'Server rejected connection: {server_error}')
        except exceptions.ClientConnectionError as client_error:
            self._fail(f'Error connecting to debusine: {client_error}')

        return result

    def _convert_local_paths_to_paths_in_artifact(
        self,
        upload_paths: List[str],
        upload_base_directory: Optional[str],
    ) -> dict[str, Path]:
        """
        Transform path of local files into paths inside the new artifact.

        This function takes the paths of the local files listed in upload_paths
        and computes their final paths inside the artifact. When
        upload_base_path is None, then that path is just the basename of the
        file (i.e. without any intermediary directory). Otherwise that path is
        the relative path of the local file within the directory listed in
        upload_base_directory.

        :returns dict: A dictionary mapping the paths inside the artifact to the
           absolute path of the local file.
        :param upload_paths: list of files. If relative they are relative to
           upload_base_directory
        :param upload_base_directory: if None use basename of each file (
           files can be relative or absolute). If not None: files must be
           in the directory that pathname is relative to it.
        """
        files = {}
        errors = []

        if upload_base_directory is not None:
            upload_base_directory = Path(upload_base_directory).absolute()

        for local_path in upload_paths:
            if upload_base_directory is None:
                local_path = Path(local_path)
                local_absolute_path = local_path.absolute()
                artifact_path = local_absolute_path.name
            else:
                local_absolute_path = upload_base_directory.joinpath(
                    local_path
                ).absolute()
                try:
                    artifact_path = str(
                        local_absolute_path.relative_to(upload_base_directory)
                    )
                except ValueError:
                    self._fail(
                        f"{local_path} must be inside {upload_base_directory}"
                    )
            if local_absolute_path.is_file():
                if artifact_path in files.keys():
                    self._fail(
                        "Cannot create artifact: two files with the "
                        f"same path: {local_path} and {files[artifact_path]}"
                    )
                files[artifact_path] = local_absolute_path
            elif not local_absolute_path.exists():
                errors.append(
                    f"Cannot upload {local_absolute_path}: does not exist"
                )
            else:
                errors.append(
                    f"Cannot upload {local_absolute_path}: must be a file"
                )

        if errors:
            self._fail("\n".join(errors))

        return files

    def _create_artifact(
        self,
        debusine,
        artifact_type,
        workspace,
        upload_paths,
        upload_base_directory,
        data_yaml,
    ):
        if data_yaml is not None:
            try:
                data = yaml.safe_load(data_yaml)
            except YAMLError as err:
                self._fail(
                    f"Error parsing YAML: {err}",
                    summary="Artifact not created. Fix the data YAML.",
                )

            if (data_type := type(data)) != dict:
                self._fail(
                    f"Data must be a dictionary. It is: {data_type.__name__}"
                )
        else:
            data = {}

        files_in_artifact = self._convert_local_paths_to_paths_in_artifact(
            upload_paths, upload_base_directory
        )

        artifact_path_to_filemodel = {}
        for artifact_path, local_path in files_in_artifact.items():
            artifact_path_to_filemodel[artifact_path] = FileModel.create(
                local_path
            )

        artifact_request = ArtifactRequest(
            category=artifact_type,
            workspace=workspace,
            files=artifact_path_to_filemodel,
            data=data,
        )

        try:
            artifact_created = self._api_call_or_fail(
                debusine.artifact_create, artifact_request
            )
        except DebusineError as err:
            output = {"result": "failure", "error": err.asdict()}
            self._print_yaml(output)
        else:
            output = {
                "result": "success",
                "message": f"New artifact created in {debusine.api_url} "
                f"in workspace {artifact_created.workspace} "
                f"with id {artifact_created.id}.",
                "artifact_id": artifact_created.id,
                "files_to_upload": len(artifact_created.files_to_upload),
            }

            files_to_upload = {}
            for artifact_path in artifact_created.files_to_upload:
                files_to_upload[artifact_path] = files_in_artifact[
                    artifact_path
                ]

            self._print_yaml(output)
            self._api_call_or_fail(
                debusine.upload_files,
                artifact_created.id,
                files_to_upload,
            )
