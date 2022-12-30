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

from debusine.client import exceptions
from debusine.client.debusine import Debusine
from debusine.client.models import (
    ArtifactRequest,
    WorkRequest,
)
from debusine.test import TestHelpersMixin


class DebusineTests(TestHelpersMixin, TestCase):
    """Tests for the Debusine class."""

    def setUp(self) -> None:
        """Initialize tests."""
        self.api_url = "https://debusine.debian.org/api"
        self.api_test_url = f"{self.api_url}/1.0/test-endpoint"

        self.post_work_request_response = {
            'id': 11,
            'task_name': 'sbuild',
            'status': 'pending',
        }

    def responses_add_test_endpoint(self, status):
        """
        Add a response (requests.get() will receive this response).

        Used for testing the debusine API client low level methods.
        """
        responses.add(
            responses.GET,
            self.api_test_url,
            json={'id': 12},
            status=status,
        )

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

    @responses.activate
    def test_api_request_not_found_raise_exception(self):
        """Raise WorkRequestNotFound if the request returns 404."""
        self.responses_add_test_endpoint(status=requests.codes.not_found)
        debusine = Debusine(self.api_url, 'token-for-debian')
        with self.assertRaises(exceptions.NotFoundError):
            debusine._api_request('GET', self.api_test_url, requests.codes.ok)

        self.assert_token_key_included_in_all_requests('token-for-debian')

    @responses.activate
    def test_api_request_returns_not_json_raise_exception(self):
        """Raise UnexpectedResponseError if body is not a valid JSON."""
        responses.add(
            responses.GET,
            self.api_test_url,
            body='Something that is not JSON as client expects',
        )
        debusine = Debusine(self.api_url, 'token-for-debian')
        with self.assertRaisesRegex(
            exceptions.UnexpectedResponseError,
            fr'^Server \({self.api_test_url}\) did not return valid object$',
        ):
            debusine._api_request('GET', self.api_test_url, WorkRequest)

        self.assert_token_key_included_in_all_requests('token-for-debian')

    @responses.activate
    def test_api_request_raise_client_connection_error(self):
        """Raise ClientConnectionError for RequestException/ConnectionError."""
        debusine = Debusine(self.api_url, 'token-for-debian')

        for exception in (
            requests.exceptions.RequestException,
            ConnectionError,
        ):
            with self.subTest(exception=exception):
                responses.add(
                    responses.GET,
                    self.api_test_url,
                    body=exception(),
                )

                with self.assertRaisesRegex(
                    exceptions.ClientConnectionError,
                    rf'^Cannot connect to {self.api_test_url}. Error: $',
                ):
                    debusine._api_request('GET', self.api_test_url, WorkRequest)

    @responses.activate
    def test_api_request_raise_unexpected_error(self):
        """Raise UnexpectedResponseError for unexpected status code."""
        self.responses_add_test_endpoint(status=requests.codes.teapot)
        debusine = Debusine(self.api_test_url, 'token-for-debian')
        with self.assertRaisesRegex(
            exceptions.UnexpectedResponseError,
            r'^Server returned unexpected status code: 418 '
            rf'\({self.api_test_url}\)$',
        ):
            debusine._api_request('GET', self.api_test_url, WorkRequest)

        self.assert_token_key_included_in_all_requests('token-for-debian')

    @responses.activate
    def test_api_request_raise_token_disabled_error(self):
        """Raise TokenDisabledError: server returned HTTP 403."""
        responses.add(
            responses.GET,
            self.api_test_url,
            status=requests.codes.forbidden,
        )

        token = 'b3ecf243c43'
        debusine = Debusine(self.api_test_url, token)
        with self.assertRaisesRegex(
            exceptions.ClientForbiddenError,
            rf'^HTTP 403. Token \({token}\) is invalid or disabled$',
        ):
            debusine._api_request('GET', self.api_test_url, WorkRequest)

    @responses.activate
    def test_api_request_raise_debusine_error(self):
        """Raise DebusineError: server returned HTTP 400 and error message."""
        title = "Cannot update task"
        detail = "Invalid task_name"
        errors = {"field": "invalid value"}

        self.responses_add_problem(
            responses.GET, self.api_test_url, title, detail, errors
        )

        debusine = Debusine(self.api_test_url, 'token-for-debian')
        with self.assertRaises(exceptions.DebusineError) as debusine_error:
            debusine._api_request('GET', self.api_test_url, WorkRequest)

        exception = debusine_error.exception

        self.assertEqual(
            exception.problem,
            {"title": title, "detail": detail, "validation_errors": errors},
        )

    @responses.activate
    def test_api_request_raise_unexpected_response_400_no_error_msg(self):
        """Raise UnexpectedError: server returned HTTP 400 and no error msg."""
        responses.add(
            responses.GET,
            self.api_test_url,
            json={'foo': 'bar'},
            status=requests.codes.bad_request,
        )
        debusine = Debusine(self.api_test_url, 'token-for-debian')
        with self.assertRaisesRegex(
            exceptions.UnexpectedResponseError,
            '^Server returned unexpected status code: 400 '
            fr'\({self.api_test_url}\)$',
        ):
            debusine._api_request('GET', self.api_test_url, WorkRequest)

    @responses.activate
    def test_api_request_raise_unexpected_response_400_no_json(self):
        """Raise UnexpectedError: server returned HTTP 400 and no JSON."""
        responses.add(
            responses.GET,
            self.api_test_url,
            body='Not including JSON',
            status=requests.codes.bad_request,
        )
        debusine = Debusine(self.api_test_url, 'token-for-debian')
        with self.assertRaisesRegex(
            exceptions.UnexpectedResponseError,
            '^Server returned unexpected status code: 400 '
            fr'\({self.api_test_url}\)$',
        ):
            debusine._api_request('GET', self.api_test_url, WorkRequest)

    @responses.activate
    def test_api_request_submit_data(self):
        """Data is submitted to the server in a POST request."""
        responses.add(
            responses.POST,
            self.api_test_url,
            status=requests.codes.ok,
            json={'id': 14},
        )
        debusine = Debusine(self.api_test_url, 'token-for-debian')

        data = {'foo': 'bar'}

        debusine._api_request('POST', self.api_test_url, WorkRequest, data=data)

        self.assert_token_key_included_in_all_requests('token-for-debian')
        self.assertEqual(json.loads(responses.calls[0].request.body), data)

    @responses.activate
    def test_debusine_error_details_combinations_everything(self):
        """Test combinations of status and body for _debusine_error_details."""
        json_with_error_message = {'title': 'error message'}
        no_json = 'There is no JSON'

        content_type_problem = 'application/problem+json'
        content_type_not_problem = 'application/json'

        all_tests = [
            {
                'body': json_with_error_message,
                'expected': json_with_error_message,
                'content_type': content_type_problem,
            },
            {
                'body': json_with_error_message,
                'expected': None,
                'content_type': content_type_not_problem,
            },
            {
                'body': no_json,
                'expected': None,
                'content_type': content_type_problem,
            },
            {
                'body': json_with_error_message,
                'expected': None,
                'content_type': content_type_not_problem,
            },
            {
                'body': no_json,
                'expected': None,
                'content_type': content_type_problem,
            },
        ]

        for test in all_tests:
            with self.subTest(test=test):
                responses.reset()
                kwargs = {'content_type': test['content_type']}

                if isinstance(test['body'], dict):
                    kwargs['json'] = test['body']
                else:
                    kwargs['body'] = test['body']

                responses.add(responses.GET, self.api_test_url, **kwargs)
                response = requests.get(self.api_test_url)

                error = Debusine._debusine_problem(response)

                self.assertEqual(error, test['expected'])

    def test_api_request_get_with_body_raise_value_error(self):
        """Raise ValueError if passing a body for the GET method."""
        debusine = Debusine(self.api_test_url, 'token-for-debian')
        with self.assertRaisesRegex(
            ValueError, '^data argument not allowed with HTTP GET$'
        ):
            debusine._api_request(
                'GET', self.api_test_url, WorkRequest, data={}
            )

    def test_api_request_only_valid_methods(self):
        """Raise ValueError if the method is not recognized."""
        debusine = Debusine(self.api_test_url, 'token-for-debian')
        with self.assertRaisesRegex(
            ValueError, '^Method must be one of: GET, POST$'
        ):
            debusine._api_request('BAD-METHOD', self.api_test_url, WorkRequest)

    @staticmethod
    def files_for_artifact() -> dict:
        """Return dictionary with files to upload in an artifact."""
        return {
            "README": {
                "size": 10,
                "checksums": {"sha256": "aaaab"},
                "type": "file",
            },
            ".dirstamp": {
                "size": 0,
                "checksums": {"sha256": "bbbba"},
                "type": "file",
            },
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

        artifact_to_post = ArtifactRequest(
            category="debian:dsc", workspace=workspace, files=files, data={}
        )

        actual_artifact_response = debusine.artifact_create(artifact_to_post)

        self.assertEqual(actual_artifact_response, create_artifact_response)

        self.assert_token_key_included_in_all_requests('token-for-debian')
        self.assertEqual(
            json.loads(responses.calls[0].request.body),
            artifact_to_post.dict(
                include={"category", "data", "workspace", "files"}
            ),
        )

    @staticmethod
    def responses_add_problem(
        method,
        url,
        title,
        detail=None,
        validation_errors=None,
        status=requests.codes.bad_request,
    ):
        """Add a debusine problem+json to responses."""
        response = {"title": title}

        if detail is not None:
            response["detail"] = detail

        if validation_errors is not None:
            response["validation_errors"] = validation_errors

        responses.add(
            method,
            url,
            json=response,
            content_type="application/problem+json",
            status=status,
        )

    @responses.activate
    def test_artifact_create_no_workspace(self):
        """Client try to create an artifact in a non-existing workspace."""
        files = self.files_for_artifact()

        workspace_name = "debian"
        problem_title = f'Workspace "{workspace_name}" cannot be found'

        self.responses_add_problem(
            responses.POST,
            f"{self.api_url}/1.0/artifact/",
            problem_title,
        )

        debusine = Debusine(self.api_url, "token-for-debian")

        artifact_to_post = ArtifactRequest(
            category="debian:dsc",
            workspace=workspace_name,
            files=files,
            data={},
        )

        with self.assertRaises(exceptions.DebusineError) as debusine_error:
            debusine.artifact_create(artifact_to_post)

        exception = debusine_error.exception

        self.assertEqual(exception.problem, {"title": problem_title})

    @responses.activate
    def test_upload_files(self):
        """Client upload files to the server (Debusine.upload_files)."""
        debusine = Debusine(self.api_url, "token-for-debian")

        file_relative = self.create_temporary_file("main.c", b"test00")

        file_paths = [
            self.create_temporary_file("README", b"test01"),
            self.create_temporary_file("AUTHORS?", b"test02"),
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
