# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""DebusineHttpClient interact with the debusine server API."""

from typing import Optional

from pydantic import ValidationError

import requests

from requests.compat import json  # noqa: I202

from debusine.client import exceptions


class DebusineHttpClient:
    """DebusineHttpClient interact with the debusine server API."""

    def __init__(self, api_url: str, token: str):
        """Initialize DebusineHttpClient."""
        self._api_url = api_url
        self._token = token

        self._session: Optional[requests.Session] = None

    def get(self, path: str, expected_class):
        """Make an HTTP GET request to path, return object of expected_class."""
        return self._api_request("GET", path, expected_class)

    def post(self, path: str, expected_class, data):
        """
        Make an HTTP POST request to path.

        Send data and return an object of expected_class.
        """
        return self._api_request("POST", path, expected_class, data)

    def _ensure_session(self):
        if self._session is None:
            self._session = requests.Session()

    def _api_request(self, method, path, expected_class, data=None):
        """
        Request to the server.

        :param method: HTTP method (GET, POST, ...).
        :param path: self._api_url + path is the URL to request.
        :param expected_class: expected object class that the server.
          will return. Used to deserialize the response and return an object
        :return: an object of the expected_class.
        :raises exceptions.UnexpectedResponseError: the server didn't return
          a valid JSON.
        :raises exceptions.WorkRequestNotFound: the server could not find the
          work request.
        :raises exceptions.ClientConnectionError: the client could not connect
          to the server.
        :raises ValueError: invalid options passed.
        :raises exceptions.ClientForbiddenError: the server returned HTTP 403.
        :raises DebusineError: the server returned HTTP 400. Contains the
          detail message.
        """
        self._ensure_session()

        method_to_func = {
            'GET': self._session.get,
            'POST': self._session.post,
        }

        if method not in method_to_func:
            allowed_methods = ", ".join(method_to_func.keys())
            raise ValueError(f'Method must be one of: {allowed_methods}')

        if data is not None and method == 'GET':
            raise ValueError('data argument not allowed with HTTP GET')

        optional_kwargs = {}

        if data is not None:
            optional_kwargs = {'json': data}

        url = self._api_url + path

        try:
            response = method_to_func[method](
                url, headers={'Token': self._token}, **optional_kwargs
            )
        except (requests.exceptions.RequestException, ConnectionError) as exc:
            raise exceptions.ClientConnectionError(
                f'Cannot connect to {url}. Error: {str(exc)}'
            ) from exc

        if response.status_code == requests.codes.ok:
            try:
                return expected_class.parse_raw(response.content)
            except ValidationError as exc:
                raise exceptions.UnexpectedResponseError(
                    f"Server ({url}) did not return valid object"
                ) from exc
        elif response.status_code == requests.codes.not_found:
            raise exceptions.NotFoundError(f'Not found ({url})')
        elif response.status_code == requests.codes.forbidden:
            raise exceptions.ClientForbiddenError(
                f"HTTP 403. Token ({self._token}) is invalid or disabled"
            )
        elif error := self._debusine_problem(response):
            raise exceptions.DebusineError(error)
        else:
            raise exceptions.UnexpectedResponseError(
                f'Server returned unexpected status '
                f'code: {response.status_code} ({url})'
            )

    @staticmethod
    def _debusine_problem(response) -> Optional[dict]:
        """If response is an application/problem+json returns the body JSON."""
        if response.headers["content-type"] == "application/problem+json":
            try:
                content = response.json()
            except json.JSONDecodeError:
                return None

            return content

        return None
