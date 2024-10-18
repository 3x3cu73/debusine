# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for queue and worker pool summaries."""

from django.test import override_settings

from debusine.db.models import WorkRequest
from debusine.server.status import WorkerStatus, WorkersPendingWorkRequests
from debusine.tasks.tests.test_simplesystemimagebuild import (
    SimpleSystemImageBuildTests,
)
from debusine.test.django import TestCase


class WorkerStatusTests(TestCase):
    """Tests for WorkerStatus."""

    @override_settings(DISABLE_AUTOMATIC_SCHEDULING=True)
    # no scheduling: created work requests stay in "pending" instead of
    # being configured (and potentially failed depending on the task_data)
    def test_get_architecture_status_host_architecture_in_task_data(self):
        """
        get_architecture_status with work requests with "host_architecture".

        Test that connected workers are counted as available.
        """
        # Create three work requests of type sbuild
        self.playground.create_work_request(
            task_name="sbuild",
            task_data={"host_architecture": "amd64"},
            status=WorkRequest.Statuses.PENDING,
        )
        self.playground.create_work_request(
            task_name="sbuild",
            task_data={"host_architecture": "amd64"},
            status=WorkRequest.Statuses.PENDING,
        )
        self.playground.create_work_request(
            task_name="sbuild",
            task_data={"host_architecture": "arm64"},
            status=WorkRequest.Statuses.PENDING,
        )

        # Create two connected workers
        worker_amd64_1 = self.playground.create_worker(
            extra_dynamic_metadata={
                "system:architecture": "amd64",
                "system:architectures": ["amd64", "i386"],
            }
        )
        worker_amd64_1.mark_connected()

        worker_arm64_1 = self.playground.create_worker(
            extra_dynamic_metadata={
                "system:architecture": "arm64",
                "system:architectures": ["arm64"],
            }
        )
        worker_arm64_1.mark_connected()

        worker_arm64_2 = self.playground.create_worker(
            extra_dynamic_metadata={
                "system:architecture": "arm64",
                "system:architectures": ["arm64"],
            }
        )
        worker_arm64_2.mark_connected()

        # Create non-connected worker (will not appear as available
        # worker in the count for arm64)
        self.playground.create_worker(
            extra_dynamic_metadata={
                "system:architecture": "arm64",
                "system:architectures": ["arm64"],
            }
        )

        actual = WorkerStatus.get_architecture_status()

        expected = {
            "amd64": WorkersPendingWorkRequests(
                workers=1, work_requests_pending=2
            ),
            "arm64": WorkersPendingWorkRequests(
                workers=2, work_requests_pending=1
            ),
            "i386": WorkersPendingWorkRequests(
                workers=1, work_requests_pending=0
            ),
        }

        self.assertEqual(actual, expected)

    @override_settings(DISABLE_AUTOMATIC_SCHEDULING=True)
    # no scheduling: created work requests stay in "pending" instead of
    # being configured (and potentially failed depending on the task_data)
    def test_get_architecture_status_host_architecture_not_in_task_data(
        self,
    ):
        """
        get_architecture_status work requests without "host_architecture".

        Work requests without system_architecture. Internally the
        Task.host_architecture() method is used.
        """
        # Create one work request of type simplesystemimagebuild
        expected_architecture = SimpleSystemImageBuildTests.SAMPLE_TASK_DATA[
            "bootstrap_options"
        ]["architecture"]

        self.playground.create_work_request(
            task_name="simplesystemimagebuild",
            task_data=SimpleSystemImageBuildTests.SAMPLE_TASK_DATA,
            status=WorkRequest.Statuses.PENDING,
        )

        actual = WorkerStatus.get_architecture_status()

        expected = {
            expected_architecture: WorkersPendingWorkRequests(
                workers=0, work_requests_pending=1
            ),
        }

        self.assertEqual(actual, expected)

    def test_get_architecture_status_no_host_architecture(self):
        """
        get_architecture_status: work request without architecture.

        Work request without "host_architecture" and host_architecture()"
        returns None.
        """
        self.playground.create_work_request(
            task_name="noop",
            status=WorkRequest.Statuses.PENDING,
        )

        actual = WorkerStatus.get_architecture_status()

        self.assertEqual(actual, {})

    def test_get_architecture_status_no_pending_work_requests(self):
        """
        get_architecture_status: no pending work requests.

        Empty dictionary because no pending work requests and no workers.
        """
        self.playground.create_work_request(
            task_name="sbuild",
            task_data={"host_architecture": "amd64"},
            status=WorkRequest.Statuses.RUNNING,
        )

        self.assertEqual(WorkerStatus.get_architecture_status(), {})

    def test_get_architecture_status_without_work_requests_connected_workers(
        self,
    ):
        """
        Architectures without work requests neither connected worker.

        Those architectures are listed with workers=0 work_requests_pending=0
        """
        self.playground.create_worker(
            extra_dynamic_metadata={"system:architectures": ["arch1", "arch2"]}
        )

        worker = self.playground.create_worker(
            extra_dynamic_metadata={"system:architectures": ["arch3"]}
        )
        worker.token.disable()

        self.assertEqual(
            WorkerStatus.get_architecture_status(),
            {
                "arch1": WorkersPendingWorkRequests(
                    workers=0, work_requests_pending=0
                ),
                "arch2": WorkersPendingWorkRequests(
                    workers=0, work_requests_pending=0
                ),
            },
        )
