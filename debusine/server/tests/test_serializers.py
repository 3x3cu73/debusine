# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for serializers."""

from unittest import TestCase

from debusine.db.models import WorkRequest
from debusine.server.serializers import (
    WorkRequestCompletedSerializer,
    WorkRequestSerializer,
    WorkerRegisterSerializer,
)


class WorkerRequestSerializerTests(TestCase):
    """Tests for WorkRequestSerializer"""

    def test_expected_fields(self):
        """Assert expected fields are defined in the serializer"""
        work_request = WorkRequest()

        work_request_serializer = WorkRequestSerializer(work_request)
        data = work_request_serializer.data

        self.assertEqual(
            set(data.keys()),
            {
                'pk',
                'task_name',
                'created_at',
                'worker',
                'task_data',
                'state',
                'result',
            },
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
        """Serializer accept {"result": "Success" }"""
        work_request_completed_serializer = WorkRequestCompletedSerializer(
            data={'result': 'Success'}
        )
        self.assertTrue(work_request_completed_serializer.is_valid())
        self.assertEqual(
            work_request_completed_serializer.validated_data['result'],
            'Success',
        )

    def test_not_accept_unknown_result(self):
        """Serializer does not accept unrecognised result"""
        work_request_completed_serializer = WorkRequestCompletedSerializer(
            data={'result': 'something'}
        )
        self.assertFalse(work_request_completed_serializer.is_valid())
