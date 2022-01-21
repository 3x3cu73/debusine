# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for scheduler."""

import threading

from django.db import transaction
from django.test import TransactionTestCase
from django.utils import timezone

from debusine.db.models import Token, WorkRequest, Worker
from debusine.server.scheduler import schedule
from debusine.tasks.sbuild import Sbuild


class TestScheduler(TransactionTestCase):
    """Test scheduler."""

    SAMPLE_TASK_DATA = {
        "input": {
            "source_package_url": (
                "http://deb.debian.org/pool/pillow_8.1.2+dfsg-0.3.dsc"
            )
        },
        "distribution": "unstable",
        "host_architecture": "amd64",
        "build_components": [
            "any",
            "all",
        ],
        "sbuild_options": [
            "--post-build-commands=/usr/local/bin/post-process %SBUILD_CHANGES",
        ],
    }

    @classmethod
    def create_worker(cls):
        """Create and return a Worker"""
        token = Token.objects.create()
        worker = Worker.objects.create_with_fqdn('worker.lan', token)

        sbuild_chroots = "%s-%s" % (
            cls.SAMPLE_TASK_DATA['distribution'],
            cls.SAMPLE_TASK_DATA['host_architecture'],
        )

        worker.dynamic_metadata = {
            'sbuild:version': Sbuild.TASK_VERSION,
            'sbuild:chroots': [sbuild_chroots],
        }

        worker.connected_at = timezone.now()
        worker.save()

        return worker

    @classmethod
    def create_work_request(cls):
        """Create and return a WorkRequest"""
        work_request = WorkRequest.objects.create(task_name='sbuild')
        work_request.task_data = cls.SAMPLE_TASK_DATA
        work_request.save()

        return work_request

    def test_worker_connected_assigned_a_work_request(self):
        """schedule() returns the updates and returns a work_request"""
        work_request_1 = self.create_work_request()
        work_request_2 = self.create_work_request()

        # Verify initial work_requests state
        self.assertIsNone(work_request_1.worker)
        self.assertEqual(work_request_1.state, WorkRequest.States.PENDING)

        self.assertIsNone(work_request_2.worker)
        self.assertEqual(work_request_2.state, WorkRequest.States.PENDING)

        # Create worker_1 and assigns to work_request_1
        worker_1 = self.create_worker()
        work_request_1.assign_worker(worker_1)

        # Create worker_2 (and is available to be assigned a work...)
        worker_2 = self.create_worker()

        # schedule() returns work_request_2 (the modified one)
        self.assertEqual(schedule(), work_request_2)

        work_request_2.refresh_from_db()

        # Verify that work_request_2 has worker_2 assigned
        self.assertEqual(work_request_2.worker, worker_2)

        # WorkRequest.States changes from PENDING to RUNNING when
        # the Worker retrieves it
        self.assertEqual(work_request_2.state, WorkRequest.States.PENDING)

    def test_worker_cannot_run_work_request(self):
        """schedule() finds that no worker can execute the work request"""
        self.create_work_request()

        worker = self.create_worker()

        # The work request is for unstable-amd64
        worker.dynamic_metadata = {'sbuild:chroots': ['stable-amd64']}
        worker.save()

        self.assertIsNone(schedule())

    def test_invalid_task_data(self):
        """schedule() returns None. work_request.task_data is invalid"""
        work_request = self.create_work_request()
        work_request.task_data = {}  # invalid: it's missing required properties
        work_request.save()

        self.create_worker()

        self.assertIsNone(schedule())

    def test_worker_not_connected_not_assigned_a_work_request(self):
        """schedule() returns None and the work_request has no worker"""
        work_request = self.create_work_request()
        worker = self.create_worker()
        worker.connected_at = None
        worker.save()

        self.assertIsNone(schedule())

        work_request.refresh_from_db()

        self.assertIsNone(work_request.worker)

    def test_worker_connected_not_assigned_if_already_assigned(self):
        """schedule() returns None: work_request was already PENDING"""
        work_request_01 = self.create_work_request()
        self.create_work_request()

        worker = self.create_worker()

        work_request_01.worker = worker
        work_request_01.state = WorkRequest.States.PENDING
        work_request_01.save()

        # There is a pending WorkRequest but no Worker is available
        # (the only Worker has a task assigned)
        self.assertIsNone(schedule())

    def test_no_workers_no_tasks(self):
        """schedule() returns None: no workers neither work requests"""
        self.assertIsNone(schedule())

    def test_no_workers_no_work_requests(self):
        """schedule() return None if no workers or work requests exist"""
        self.assertIsNone(schedule())

    def test_schedule_when_worker_is_locked(self):
        """schedule() fails when it fails to lock the Worker"""
        self.create_work_request()
        worker = self.create_worker()
        event_locked = threading.Event()
        event_finish = threading.Event()

        def lock_worker():
            with transaction.atomic():
                Worker.objects.select_for_update().get(id=worker.id)
                event_locked.set()
                event_finish.wait()

        thread = threading.Thread(target=lock_worker)
        thread.start()
        event_locked.wait()

        try:
            self.assertIsNone(schedule())
        finally:
            event_finish.set()
            thread.join()

    def test_schedule_when_work_request_is_locked(self):
        """schedule() fails when it fails to lock the WorkRequest"""
        work_request = self.create_work_request()
        self.create_worker()
        event_locked = threading.Event()
        event_finish = threading.Event()

        def lock_work_request():
            with transaction.atomic():
                WorkRequest.objects.select_for_update().get(id=work_request.id)
                event_locked.set()
                event_finish.wait()

        thread = threading.Thread(target=lock_work_request)
        thread.start()
        event_locked.wait()

        try:
            self.assertIsNone(schedule())
        finally:
            event_finish.set()
            thread.join()
