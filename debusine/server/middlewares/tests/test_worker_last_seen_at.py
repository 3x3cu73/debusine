# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the WorkerLastSeenAtMiddleware."""

from django.utils import timezone

from rest_framework import status

from debusine.test.django import TestCase


class WorkerLastSeenAtMiddlewareTests(TestCase):
    """Test WorkerLastSeenAtMiddleware."""

    def setUp(self):
        """Set up objects for the tests."""
        self.worker_1 = self.playground.create_worker()
        self.worker_2 = self.playground.create_worker()

    def test_update_last_seen_at(self):
        """Any request with the worker's token updates last_seen_at."""
        self.assertIsNone(self.worker_1.last_seen_at)

        before = timezone.now()

        response = self.client.get("/", HTTP_TOKEN=self.worker_1.token.key)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # self.worker_1.last_seen_at was updated
        self.worker_1.refresh_from_db()
        self.assertGreaterEqual(self.worker_1.last_seen_at, before)
        self.assertLessEqual(self.worker_1.last_seen_at, timezone.now())

        # self.worker_2.last_seen_at is not changed
        self.worker_2.refresh_from_db()
        self.assertIsNone(self.worker_2.last_seen_at)

    def test_request_token_without_worker(self):
        """Request without a token works as expected."""
        response = self.client.get("/", HTTP_TOKEN="some-token-does-not-exist")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
