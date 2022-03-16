#  Copyright 2022 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.

"""Unit tests for the Debusine class."""
import unittest

import requests

import responses

from debusine.client import exceptions
from debusine.client.debusine import Debusine
from debusine.client.models import WorkRequest
from debusine.test import TestHelpersMixin


class DebusineTests(TestHelpersMixin, unittest.TestCase):
    """Tests for the Debusine class"""

    def setUp(self) -> None:
        """Initialize tests"""
        self.api_url = "https://debusine.debian.org/api"

    def responses_add_work_request(self, status=requests.codes.ok):
        """Add a response (requests.get() will receive this response)"""
        responses.add(
            responses.GET,
            f'{self.api_url}/1.0/work-request/10/detail/',
            json={'id': 10, 'status': 'running'},
            status=status,
        )

    @responses.activate
    def test_work_request_status(self):
        """Debusine.task_status returns the status of a task"""
        self.responses_add_work_request()

        for debusine_server_api_url in (
            self.api_url,
            self.api_url + '/',
            self.api_url + '///',
        ):
            with self.subTest(debusine_api_url=debusine_server_api_url):
                debusine = Debusine(debusine_server_api_url, 'token')

                self.assertEqual(
                    debusine.work_request_status(10),
                    WorkRequest(id=10, status='running'),
                )
                self.assert_token_key_included_in_all_requests('token')

    @responses.activate
    def test_work_request_status_not_found_raise_exception(self):
        """Raise WorkRequestNotFound if the Task cannot be found"""
        self.responses_add_work_request(status=requests.codes.not_found)
        debusine = Debusine(self.api_url, 'token-for-debian')
        with self.assertRaises(exceptions.NotFoundError):
            debusine.work_request_status(10)

        self.assert_token_key_included_in_all_requests('token-for-debian')

    @responses.activate
    def test_work_request_status_returns_not_json_raise_exception(self):
        """Raise UnexpectedResponseError if body is not a valid JSON"""
        responses.add(
            responses.GET,
            f'{self.api_url}/1.0/work-request/10/detail/',
            body='Something that is not JSON as client expects',
        )
        debusine = Debusine(self.api_url, 'token-for-debian')
        with self.assertRaisesRegex(
            exceptions.UnexpectedResponseError,
            r'^Server did not return JSON '
            r'\(https://debusine.debian.org/api/1.0/work-request/10/detail/\)$',
        ):
            debusine.work_request_status(10)

        self.assert_token_key_included_in_all_requests('token-for-debian')

    @responses.activate
    def test_work_request_exception_raise_exception_2(self):
        """Raise ClientConnectionError for RequestException/ConnectionError"""
        url = f'{self.api_url}/1.0/work-request/10/detail/'

        debusine = Debusine(self.api_url, 'token-for-debian')

        for exception in (
            requests.exceptions.RequestException,
            ConnectionError,
        ):
            with self.subTest(exception=exception):
                responses.add(
                    responses.GET,
                    url,
                    body=exception(),
                )

                with self.assertRaisesRegex(
                    exceptions.ClientConnectionError,
                    rf'^Cannot connect to {url}$',
                ):
                    debusine.work_request_status(10)

    @responses.activate
    def test_work_request_unexpected_server_status_code(self):
        """Raise UnexpectedResponseError for unexpected status code"""
        self.responses_add_work_request(status=requests.codes.teapot)
        debusine = Debusine(self.api_url, 'token-for-debian')
        with self.assertRaisesRegex(
            exceptions.UnexpectedResponseError,
            r'^Server returned unexpected status code: 418 '
            r'\(.*/api/1.0/work-request/10/detail/\)$',
        ):
            debusine.work_request_status(10)

        self.assert_token_key_included_in_all_requests('token-for-debian')
