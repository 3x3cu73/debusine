# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for serializers."""

from datetime import datetime
from unittest import TestCase

import pytz

from debusine.db.models import Token, WorkRequest, Worker
from debusine.server.serializers import (
    WorkRequestCompletedSerializer,
    WorkRequestSerializer,
    WorkerRegisterSerializer,
)


class WorkRequestSerializerTests(TestCase):
    """Tests for WorkRequestSerializer"""

    def setUp(self):
        """Initialize test"""
        token = Token.objects.create()

        worker = Worker.objects.create_with_fqdn('worker.lan', token)

        self.work_request = WorkRequest(
            started_at=datetime(2022, 2, 20, 15, 19, 1, 158424, pytz.UTC),
            completed_at=datetime(2022, 2, 20, 16, 2, 3, 558425, pytz.UTC),
            state=WorkRequest.States.COMPLETED,
            result=WorkRequest.Results.SUCCESS,
            worker=worker,
            task_name='sbuild',
            task_data={'arch': 'x64'},
        )

        self.work_request_serializer = WorkRequestSerializer(self.work_request)

    def test_expected_fields(self):
        """Serializer returns the expected fields"""
        self.assertEqual(
            set(self.work_request_serializer.data.keys()),
            {
                'id',
                'state',
                'worker',
                'created_at',
                'started_at',
                'completed_at',
                'duration',
                'task_name',
                'task_data',
                'result',
            },
        )

    def test_get_duration(self):
        """get_duration() returns the correct duration"""
        duration = self.work_request.completed_at - self.work_request.started_at

        self.assertEqual(
            self.work_request_serializer.get_duration(self.work_request),
            duration.seconds,
        )

    def test_get_duration_is_none_completed_at_is_none(self):
        """get_duration() returns None because completed_at is None"""
        self.work_request.completed_at = None

        self.assertIsNone(
            self.work_request_serializer.get_duration(self.work_request)
        )

    def test_get_duration_is_none_started_at_is_none(self):
        """get_duration() returns None because started_at is None"""
        self.work_request.started_at = None

        self.assertIsNone(
            self.work_request_serializer.get_duration(self.work_request)
        )


class WorkerRegisterSerializerTests(TestCase):
    """Test for WorkerRegisterSerializer class."""

    def test_expected_fields(self):
        """Expected fields are defined in the serializer."""
        worker_register_serializer = WorkerRegisterSerializer()
        data = worker_register_serializer.data

        self.assertSetEqual(set(data.keys()), {'token', 'fqdn'})


class WorkRequestCompletedSerializerTests(TestCase):
    """Test for WorkRequestCompletedSerializer class"""

    def test_accept_success(self):
        """Serializer accept {"result": "success" }"""
        work_request_completed_serializer = WorkRequestCompletedSerializer(
            data={'result': 'success'}
        )
        self.assertTrue(work_request_completed_serializer.is_valid())
        self.assertEqual(
            work_request_completed_serializer.validated_data['result'],
            'success',
        )

    def test_not_accept_unknown_result(self):
        """Serializer does not accept unrecognised result"""
        work_request_completed_serializer = WorkRequestCompletedSerializer(
            data={'result': 'something'}
        )
        self.assertFalse(work_request_completed_serializer.is_valid())
