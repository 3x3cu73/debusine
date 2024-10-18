# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Queue and worker pool summaries."""

from collections import defaultdict
from dataclasses import dataclass

from django.db.models import Count

from debusine.db.models import WorkRequest
from debusine.tasks import TaskConfigError
from debusine.tasks.models import TaskTypes, WorkerType


@dataclass
class WorkersPendingWorkRequests:
    """Number of workers and pending work requests."""

    workers: int = 0
    work_requests_pending: int = 0


class WorkerStatus:
    """Calculate the size of queues and the worker pool."""

    @classmethod
    def get_architecture_status(cls) -> dict[str, WorkersPendingWorkRequests]:
        """
        Count number of work requests and workers per architecture.

        :return: dictionary with the architectures and number of work requests
          and workers
        """
        result = {}

        workers_per_arch = cls._count_external_workers_per_architecture()

        # Add architectures with pending work requests
        for (
            arch,
            pending_work_requests,
        ) in cls._count_pending_worker_work_requests_per_architecture().items():
            result[arch] = WorkersPendingWorkRequests(
                workers=workers_per_arch.get(arch, 0),
                work_requests_pending=pending_work_requests,
            )

        # Add architectures with online workers, and no pending
        # work requests (those with pending work requests were already added)
        listed_archs = result.keys()
        available_archs = workers_per_arch.keys()

        for arch in available_archs - listed_archs:
            result[arch] = WorkersPendingWorkRequests(
                workers=workers_per_arch[arch], work_requests_pending=0
            )

        return result

    @staticmethod
    def _count_pending_worker_work_requests_per_architecture() -> (
        dict[str, int]
    ):
        """Return summary of pending WORKER work requests per architecture."""
        pending_work_requests = (
            WorkRequest.objects.pending()
            .filter(
                task_data__host_architecture__isnull=False,
                task_type=TaskTypes.WORKER,
            )
            .values("task_data__host_architecture")
            .annotate(count=Count("id"))
            .order_by()
        )

        result: defaultdict[str, int] = defaultdict(int)

        # Add architectures with pending work requests if their
        # "task_data" contains "host_architecture"

        # TODO: count work requests per architecture using WorkRequest tags
        # (when tags are implemented in Debusine) instead of using
        # task_data__host_architecture or instantiating Tasks and calling
        # host_architecture() method

        for pending_host_architecture in pending_work_requests:
            result[
                pending_host_architecture["task_data__host_architecture"]
            ] = pending_host_architecture["count"]

        # Add architectures with pending work requests if their
        # "task_data" does not contain "host_architecture".
        pending_work_requests_no_host_architecture = (
            WorkRequest.objects.pending()
            .filter(
                task_data__host_architecture__isnull=True,
                task_type=TaskTypes.WORKER,
            )
            .order_by()
        )

        for (
            pending_no_host_architecture
        ) in pending_work_requests_no_host_architecture:
            try:
                task = pending_no_host_architecture.get_task()
            except TaskConfigError:
                # When the scheduler picks this work request: will mark it
                # as aborted
                continue

            host_architecture = task.host_architecture()

            if host_architecture is None:
                continue

            result[host_architecture] += 1

        return dict(result)

    @staticmethod
    def _count_external_workers_per_architecture() -> dict[str, int]:
        """
        Return number of connected external workers per architecture.

        The same worker might be able to execute tasks for multiple
        architectures.
        """
        from debusine.db.models.workers import Worker

        result: defaultdict[str, int] = defaultdict(int)

        for worker in Worker.objects.filter(
            token__enabled=True, worker_type=WorkerType.EXTERNAL
        ):
            for arch in worker.metadata().get("system:architectures", []):
                if worker.connected():
                    result[arch] += 1
                else:
                    result.setdefault(arch, 0)

        return dict(result)
