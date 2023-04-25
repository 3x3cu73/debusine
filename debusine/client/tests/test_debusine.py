#  Copyright 2022-2023 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.

"""Unit tests for the Debusine class."""
import contextlib
import io
import json
import tarfile
import urllib
from pathlib import Path
from unittest import TestCase, mock
from unittest.mock import MagicMock

import requests

import responses

from debusine.client.debusine import Debusine
from debusine.client.local_artifact import LocalArtifact
from debusine.client.models import (
    ArtifactResponse,
    RelationCreateRequest,
    RelationResponse,
    RemoteArtifact,
    WorkRequestRequest,
    WorkRequestResponse,
)
from debusine.test import TestHelpersMixin


class DebusineTests(TestHelpersMixin, TestCase):
    """Tests for the Debusine class."""

    def setUp(self):
        """Initialize tests."""
        self.api_url = "https://debusine.debian.org/api"

        self.token = "token"
        self.debusine = Debusine(self.api_url, self.token)

    @responses.activate
    def test_work_request_status(self):
        """Debusine.work_request_status returns the status of a work request."""
        artifact_id = 10
        status = "running"
        created_at = "2023-04-27T11:56:21.242178Z"
        task_name = "sbuild"
        task_data = {}
        artifacts = []

        responses.add(
            responses.GET,
            f'{self.debusine.api_url}/work-request/10/',
            json={
                'id': artifact_id,
                'status': status,
                'created_at': created_at,
                'task_name': task_name,
                'task_data': task_data,
                'artifacts': artifacts,
            },
        )

        self.assertEqual(
            self.debusine.work_request_status(10),
            WorkRequestResponse(
                id=10,
                status='running',
                created_at=created_at,
                task_name=task_name,
                task_data=task_data,
                artifacts=artifacts,
            ),
        )
        self.assert_token_key_included_in_all_requests('token')

    @responses.activate
    def test_work_request_create_success(self):
        """Post a new work request."""
        post_work_request_response = {
            'id': 11,
            'created_at': "2023-04-18T11:54:31.242178Z",
            'task_name': 'sbuild',
            'status': 'pending',
            'task_data': {},
            'artifacts': [],
        }

        responses.add(
            responses.POST,
            f'{self.debusine.api_url}/work-request/',
            json=post_work_request_response,
        )

        work_request_to_post = WorkRequestRequest(
            task_name='sbuild', task_data={}
        )
        actual_work_request = self.debusine.work_request_create(
            work_request_to_post
        )
        expected_work_request = WorkRequestResponse(
            **post_work_request_response
        )

        self.assertEqual(actual_work_request, expected_work_request)

        self.assert_token_key_included_in_all_requests(self.token)
        self.assertEqual(
            json.loads(responses.calls[0].request.body),
            work_request_to_post.dict(include={'task_name', 'task_data'}),
        )

    def files_for_artifact(self) -> dict[str, Path]:
        """Return dictionary with files to upload in an artifact."""
        return {
            "README": self.create_temporary_file(),
            ".dirstamp": self.create_temporary_file(),
        }

    @responses.activate
    def test_artifact_get(self):
        """Test artifact_get() return ArtifactResponse."""
        artifact_id = 2
        workspace = "test"
        download_artifact_tar_gz_url = "https://example.com/path/"

        get_artifact_response = ArtifactResponse(
            id=artifact_id,
            workspace=workspace,
            download_tar_gz_url=download_artifact_tar_gz_url,
            files_to_upload=[],
        )

        responses.add(
            responses.GET,
            f"{self.api_url}/1.0/artifact/{get_artifact_response.id}/",
            json=get_artifact_response.dict(),
        )

        artifact = self.debusine.artifact_get(artifact_id)

        self.assert_token_key_included_in_all_requests(self.token)

        self.assertEqual(
            artifact,
            ArtifactResponse(
                id=artifact_id,
                workspace=workspace,
                download_tar_gz_url=download_artifact_tar_gz_url,
                files_to_upload=[],
            ),
        )

    @responses.activate
    def test_artifact_create_success(self):
        """Test artifact_create succeeds."""
        files = self.files_for_artifact()

        workspace = "test"
        work_request = 5

        create_artifact_response = ArtifactResponse(
            id=2,
            workspace=workspace,
            download_tar_gz_url="https://example.com/artifact/",
            files_to_upload=list(files.keys()),
        ).dict()

        responses.add(
            responses.POST,
            f"{self.api_url}/1.0/artifact/",
            json=create_artifact_response,
            status=requests.codes.created,
        )

        artifact_to_post = LocalArtifact(
            category="debian:dsc", files=files, data={}
        )

        actual_artifact_response = self.debusine.artifact_create(
            artifact_to_post, workspace=workspace, work_request=work_request
        )

        self.assertEqual(actual_artifact_response, create_artifact_response)

        self.assert_token_key_included_in_all_requests(self.token)

        self.assertEqual(
            json.loads(responses.calls[0].request.body),
            artifact_to_post.serialize_for_create_artifact(
                workspace=workspace, work_request=work_request
            ),
        )

    @responses.activate
    def test_upload_files(self):
        """Client upload files to the server (Debusine.upload_files)."""
        file_relative = self.create_temporary_file(prefix="main.c")

        file_paths = [
            self.create_temporary_file(prefix="README"),
            self.create_temporary_file(prefix="AUTHORS?"),
            file_relative,
        ]

        artifact_id = 2

        urls = []
        for file_path in file_paths:
            file_path_encoded = urllib.parse.quote(file_path.name)
            url = (
                f"{self.api_url}/{Debusine.API_VERSION}/artifact/"
                f"{artifact_id}/files/{file_path_encoded}/"
            )
            responses.add(responses.PUT, url)
            urls.append(url)

        files_to_upload = {}
        for file_path in file_paths:
            files_to_upload[file_path.name] = file_path

        files_to_upload[file_relative.name] = file_relative.relative_to(
            file_relative.parent
        )

        self.debusine.upload_files(
            artifact_id, files_to_upload, file_relative.parent
        )

        for url in urls:
            self.assertTrue(responses.assert_call_count(url, 1))

    def test_upload_files_invalid_base_directory(self):
        """Base directory is None but there is a relative file path."""
        file_path = "src/main.c"

        files_to_upload = {"some/file/main.c": Path(file_path)}

        artifact_id = 2

        with self.assertRaisesRegex(
            ValueError,
            f"{file_path} is relative: base_directory parameter cannot be None",
        ):
            self.debusine.upload_files(artifact_id, files_to_upload, None)

    @responses.activate
    def test_upload_artifact(self):
        """upload_artifact() uploads the artifact and associated files."""
        category = "test"
        workspace = "System"
        work_request = 6

        data = {"a": "b"}
        filename = "README.txt"
        file_path = self.create_temporary_file()
        files = {
            filename: file_path,
            "already-uploaded-file.txt": self.create_temporary_file(),
        }

        local_artifact = LocalArtifact(
            category=category, data=data, files=files
        )

        remote_id = 2

        # Create the artifact request
        responses.add(
            "POST",
            f"{self.debusine.api_url}/artifact/",
            ArtifactResponse(
                id=remote_id,
                workspace=workspace,
                download_tar_gz_url="https://example.com/path/",
                files_to_upload=[filename],
            ).json(),
            status=requests.codes.created,
        )

        # Upload the file request
        responses.add(
            "PUT",
            f"{self.debusine.api_url}/artifact/{remote_id}/files/{filename}/",
        )
        remote_artifact = self.debusine.upload_artifact(
            local_artifact, workspace=workspace, work_request=work_request
        )
        self.assertEqual(
            remote_artifact,
            RemoteArtifact(id=remote_id, workspace=workspace),
        )

        self.assertEqual(len(responses.calls), 2)

    @responses.activate
    def test_relation_create(self):
        """relation_create() makes an HTTP post."""
        artifact_id = 1
        target_id = 2
        relation_type = "extends"

        url = self.api_url + "/1.0/artifact-relation/"

        response_body = RelationResponse(
            id=7, artifact=artifact_id, target=target_id, type=relation_type
        )
        responses.add(
            responses.POST,
            url,
            json=dict(response_body),
        )

        self.debusine.relation_create(artifact_id, target_id, relation_type)

        responses.assert_call_count(url, 1)

        request_body = json.loads(responses.calls[0].request.body)

        self.assertEqual(
            request_body,
            RelationCreateRequest(
                artifact=artifact_id, target=target_id, type=relation_type
            ),
        )

    def add_get_download_artifact_response(self) -> ArtifactResponse:
        """
        Call responses.add("GET", "/api/1.0/artifact) with an Artifact.

        Return the ArtifactResponse that has been created.
        """
        artifact_id = 17
        url_download_artifact = (
            f"https://debusine.example.com/"
            f"artifact/{artifact_id}/?archive=tar.gz"
        )

        # Set endpoint to download artifact's information
        url_artifact_information = self.api_url + f"/1.0/artifact/{artifact_id}"
        artifact_response = ArtifactResponse(
            id=artifact_id,
            workspace="test",
            download_tar_gz_url=url_download_artifact,
            files_to_upload=[],
        )
        responses.add(
            "GET", url_artifact_information, body=artifact_response.json()
        )

        return artifact_response

    def download_artifact(
        self,
        server_body: io.BytesIO,
        artifact_id: int,
        destination: Path,
        *,
        verbosity: int,
        tarball: bool,
    ):
        """Mock _get_fileobj_streaming, call self.debusine.download_artifact."""
        patcher = mock.patch.object(
            self.debusine, "_get_fileobj_streaming", autospec=True
        )
        mocked = patcher.start()
        mocked.return_value = server_body
        self.addCleanup(patcher.stop)

        return self.debusine.download_artifact(
            artifact_id, destination, verbosity=verbosity, tarball=tarball
        )

    @responses.activate
    def test_download_artifact_failed(self):
        """download_artifact() download an invalid tar file Raise exeption."""
        artifact_response = self.add_get_download_artifact_response()

        with self.assertRaisesRegex(
            RuntimeError, r"Error untarring https://.*\. Returncode: "
        ):
            self.download_artifact(
                io.BytesIO(b"Invalid tar"),
                artifact_response.id,
                self.create_temporary_directory(),
                verbosity=0,
                tarball=False,
            )

    def create_tar(self) -> tuple[io.BytesIO, Path]:
        """
        Create a tar file with a file inside.

        :return: tuple [tarFile, Path of a file]
        """
        compressed = io.BytesIO()
        tar_file = tarfile.open(fileobj=compressed, mode="w|gz")

        file = self.create_temporary_file()
        tar_file.add(file, arcname=file.name)
        tar_file.close()

        compressed.seek(0)

        return compressed, file

    @responses.activate
    def test_download_artifact_untar(self):
        """download_artifact() download the artifact and untar it."""
        compressed, file = self.create_tar()
        downloaded_directory = self.create_temporary_directory()
        expected_artifact_response = self.add_get_download_artifact_response()

        print_mocked = self.patch_print()

        verbosity = 0

        actual_artifact_response = self.download_artifact(
            compressed,
            expected_artifact_response.id,
            downloaded_directory,
            verbosity=verbosity,
            tarball=False,
        )

        print_mocked.assert_called_with(
            f"Artifact downloaded and uncompressed into {downloaded_directory}",
            verbosity,
        )

        self.assertEqual(
            file.read_bytes(),
            (downloaded_directory / file.name).read_bytes(),
        )

        self.assertEqual(actual_artifact_response, expected_artifact_response)

    @responses.activate
    def test_download_artifact_tarball(self):
        """download_artifact() download the artifact as .tar.gz."""
        compressed, file = self.create_tar()
        downloaded_directory = self.create_temporary_directory()

        expected_artifact_response = self.add_get_download_artifact_response()
        artifact_id = expected_artifact_response.id

        print_mocked = self.patch_print()

        verbosity = 0

        self.download_artifact(
            compressed,
            expected_artifact_response.id,
            downloaded_directory,
            verbosity=verbosity,
            tarball=True,
        )

        artifact_file = downloaded_directory / f"artifact-{artifact_id}.tar.gz"

        self.assertEqual(compressed.getvalue(), artifact_file.read_bytes())

        print_mocked.assert_called_with(
            f"Artifact downloaded: {artifact_file}",
            verbosity=verbosity,
        )

    def test_get_fileobj_streaming(self):
        """Test requests.get() is called as expected."""
        patcher = mock.patch("requests.get", autospec=True)
        mocker = patcher.start()

        expected_raw = b"test"
        mocker.return_value = mock.MagicMock(
            spec=requests.models.Response, raw=expected_raw
        )
        self.addCleanup(patcher.stop)

        url = "https://debian.org"
        headers = {"User-Agent": "debusine"}

        r = self.debusine._get_fileobj_streaming(url, headers=headers)

        self.assertEqual(r, expected_raw)

        mocker.assert_called_with(url, headers=headers, stream=True)

    def patch_print(self) -> MagicMock:
        """Patch self.debusine._print and return its mock."""
        patcher = mock.patch.object(self.debusine, "_print", autospec=True)
        mocked = patcher.start()
        self.addCleanup(patcher.stop)
        return mocked

    def test_print_verbose(self):
        """Debusine._print() print the string: verbosity=1."""
        stdout = io.StringIO()

        msg = "Test"

        with contextlib.redirect_stdout(stdout):
            Debusine._print(msg, verbosity=1)

        self.assertEqual(stdout.getvalue(), msg + "\n")

    def test_print_no_verbose(self):
        """Debusine._print() do not print the string: verbosity=0."""
        stdout = io.StringIO()

        msg = "Test"

        with contextlib.redirect_stdout(stdout):
            Debusine._print(msg, verbosity=0)

        self.assertEqual(stdout.getvalue(), "")
