# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Test for the main entry point of debusine."""
from dataclasses import dataclass
from datetime import datetime
from unittest import TestCase

from debusine.client.models import ApiObject, ValidationError, WorkRequest


@dataclass
class WorkRequestForTest(ApiObject):
    """An ApiObject used in the tests"""

    id: int
    task_name: str


class ApiObjectTests(TestCase):
    """Tests for ApiObject"""

    def test_init_sets_attributes(self):
        """WorkRequest.__init__ stores the attributes"""
        work_request = WorkRequestForTest(id=2, task_name='sbuild')

        self.assertEqual(work_request.id, 2)
        self.assertEqual(work_request.task_name, 'sbuild')

    def test_validation_error_raised(self):
        """setattr() refuses unknown attributes"""
        work_request = WorkRequestForTest(id=2, task_name='sbuild')

        with self.assertRaisesRegex(
            ValidationError, '^"bad_field" not defined in WorkRequestForTest$'
        ):
            setattr(work_request, 'bad_field', 10)

    def test_init_with_unknown_attribute(self):
        """WorkRequest.__init__ raises TypeError with unknown attribute"""
        with self.assertRaisesRegex(
            TypeError,
            r'__init__\(\) got an unexpected keyword argument',
        ):
            WorkRequestForTest(id=4, bad_field='test')

    def test_asdict(self):
        """asdict() returns the dictionary"""
        work_request = WorkRequestForTest(id=2, task_name='sbuild')

        self.assertEqual(
            work_request.asdict(), {'id': 2, 'task_name': 'sbuild'}
        )


class WorkRequestTests(TestCase):
    """Tests for WorkRequest"""

    def create_work_request(self):
        """Return a new WorkRequest"""
        return WorkRequest(
            id=5,
            task_name='sbuild',
            created_at=datetime(2022, 3, 9, 11, 59, 43),
            started_at=datetime(2022, 3, 9, 11, 59, 46),
            completed_at=datetime(2022, 3, 9, 12, 00, 32),
            status='RUNNING',
            result='NA',
            worker=6,
            task_data={},
        )

    def test_work_request__str__(self):
        """__str__() return WorkRequest: {_id}"""
        work_request = self.create_work_request()

        self.assertEqual(str(work_request), 'WorkRequest: 5')
