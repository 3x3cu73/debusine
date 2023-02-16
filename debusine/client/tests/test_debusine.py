#  Copyright 2022 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.

"""Unit tests for the Debusine class."""
import json
import urllib
from pathlib import Path
from unittest import TestCase

import requests

import responses

from debusine.client.debusine import Debusine
from debusine.client.local_artifact import LocalArtifact
from debusine.client.models import WorkRequest
from debusine.test import TestHelpersMixin


class DebusineTests(TestHelpersMixin, TestCase):
    """Tests for the Debusine class."""

    def setUp(self):
        """Initialize tests."""
        self.api_url = "https://debusine.debian.org/api"
        self.api_test_url = f"{self.api_url}/1.0/test-endpoint"

        self.post_work_request_response = {
            'id': 11,
            'task_name': 'sbuild',
            'status': 'pending',
        }

    @responses.activate
    def test_work_request_status(self):
        """Debusine.work_request_status returns the status of a work request."""
        responses.add(
            responses.GET,
            f'{self.api_url}/1.0/work-request/10/',
            json={'id': 10, 'status': 'running'},
            status=requests.codes.ok,
        )

        debusine = Debusine(self.api_url, 'token')

        self.assertEqual(
            debusine.work_request_status(10),
            WorkRequest(id=10, status='running'),
        )
        self.assert_token_key_included_in_all_requests('token')

    @responses.activate
    def test_work_request_create_success(self):
        """Post a new work request."""
        responses.add(
            responses.POST,
            f'{self.api_url}/1.0/work-request/',
            json=self.post_work_request_response,
            status=requests.codes.ok,
        )
        debusine = Debusine(self.api_url, 'token-for-debian')

        work_request_to_post = WorkRequest(task_name='sbuild')
        actual_work_request = debusine.work_request_create(work_request_to_post)
        expected_work_request = WorkRequest(**self.post_work_request_response)

        self.assertEqual(actual_work_request, expected_work_request)

        self.assert_token_key_included_in_all_requests('token-for-debian')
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
    def test_artifact_create_success(self):
        """Test artifact_create succeeds."""
        files = self.files_for_artifact()

        workspace = "test"

        create_artifact_response = {
            "id": 2,
            "workspace": workspace,
            "files_to_upload": list(files.keys()),
        }

        responses.add(
            responses.POST,
            f"{self.api_url}/1.0/artifact/",
            json=create_artifact_response,
            status=requests.codes.ok,
        )
        debusine = Debusine(self.api_url, 'token-for-debian')

        artifact_to_post = LocalArtifact(
            category="debian:dsc", workspace=workspace, files=files, data={}
        )

        actual_artifact_response = debusine.artifact_create(
            artifact_to_post, workspace=workspace
        )

        self.assertEqual(actual_artifact_response, create_artifact_response)

        self.assert_token_key_included_in_all_requests('token-for-debian')
        self.assertEqual(
            json.loads(responses.calls[0].request.body),
            artifact_to_post.serialize_for_create_artifact(workspace=workspace),
        )

    @responses.activate
    def test_upload_files(self):
        """Client upload files to the server (Debusine.upload_files)."""
        debusine = Debusine(self.api_url, "token-for-debian")

        file_relative = self.create_temporary_file(
            prefix="main.c", contents=b"test00"
        )

        file_paths = [
            self.create_temporary_file(prefix="README", contents=b"test01"),
            self.create_temporary_file(prefix="AUTHORS?", contents=b"test02"),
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
            responses.add(responses.PUT, url, status=requests.codes.ok)
            urls.append(url)

        files_to_upload = {}
        for file_path in file_paths:
            files_to_upload[file_path.name] = file_path

        files_to_upload[file_relative.name] = file_relative.relative_to(
            file_relative.parent
        )

        debusine.upload_files(
            artifact_id, files_to_upload, file_relative.parent
        )

        for url in urls:
            self.assertTrue(responses.assert_call_count(url, 1))

    def test_upload_files_invalid_base_directory(self):
        """Base directory is None but there is a relative file path."""
        debusine = Debusine(self.api_url, "token-for-debian")

        file_path = "src/main.c"

        files_to_upload = {"some/file/main.c": Path(file_path)}

        artifact_id = 2

        with self.assertRaisesRegex(
            ValueError,
            f"{file_path} is relative: base_directory parameter cannot be None",
        ):
            debusine.upload_files(artifact_id, files_to_upload, None)
