#!/usr/bin/env python3

# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""
Debusine: Interacts with debusine server

Debusine fetches information, submit work requests and other operations.
"""

import requests

# Use requests.exceptions.JSONDecodeError in requests >= 2.27.0
from requests.compat import json  # noqa: I202

from debusine.client import exceptions
from debusine.client.models import WorkRequest


class Debusine:
    """Class to interact with debusine server"""

    API_VERSION = '1.0'

    def __init__(self, api_url, api_token=None):
        """
        Initialize client

        :param debusine_server_api_url: URL for the debusine server
        :param token: optional token to be used for the calls
        """
        self.api_url = api_url.rstrip('/')
        self.api_token = api_token

    def work_request_status(self, work_request_id) -> WorkRequest:
        """
        Fetch work_request_status for work_request_id

        :param work_request_id: id to fetch the status of
        :raises exceptions.UnexpectedResponseError: the server didn't return
          a valid JSON
        :raises exceptions.WorkRequestNotFound: the server could not find the
          work request
        :raises exceptions.ClientConnectionError: the client could not connect
          to the server
        """
        url = (
            f'{self.api_url}/{self.API_VERSION}/work-request/'
            f'{work_request_id}/detail/'
        )

        try:
            response = requests.get(url, headers={'Token': self.api_token})
        except (requests.exceptions.RequestException, ConnectionError) as e:
            raise exceptions.ClientConnectionError(
                f'Cannot connect to {url}'
            ) from e

        if response.status_code == requests.codes.ok:
            try:
                return WorkRequest(**response.json())
            except json.JSONDecodeError as e:
                raise exceptions.UnexpectedResponseError(
                    f'Server did not return JSON ({url})'
                ) from e
        elif response.status_code == requests.codes.not_found:
            raise exceptions.NotFoundError(f'Not found ({url})')

        else:
            raise exceptions.UnexpectedResponseError(
                f'Server returned unexpected status '
                f'code: {response.status_code} ({url})'
            )
