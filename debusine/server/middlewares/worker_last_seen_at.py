# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Middleware for updating Worker.last_seen_at."""
from collections.abc import Callable

import django
from django.utils import timezone

from debusine.db.models import Token


class WorkerLastSeenAtMiddleware:
    """
    Middleware to update Worker.last_seen_at on HTTP calls.

    Any HTTP call having the header Token: matching a Token for a Worker:
    it updates the Worker's last_seen_at field.
    """

    def __init__(
        self,
        get_response: Callable[
            [django.http.HttpRequest], django.http.HttpResponse
        ],
    ):
        """Middleware API entry point."""
        self.get_response = get_response

    def __call__(self, request: django.http.HttpRequest):
        """Middleware entry point."""
        token_key = request.headers.get("token")
        if not token_key:
            return self.get_response(request)

        # TODO: store the token in the request, use it in
        # debusine.server.views.base.IsTokenAuthenticated.token to avoid
        # looking up for the token twice
        token = Token.objects.get_token_or_none(token_key)
        if not token:
            return self.get_response(request)

        if (worker := getattr(token, "worker", None)) is None:
            return self.get_response(request)

        worker.last_seen_at = timezone.now()
        worker.save()

        return self.get_response(request)
