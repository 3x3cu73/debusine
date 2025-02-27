# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""
Backend infrastructure for provisioning cloud workers.

See docs/reference/devel-blueprints/dynamic-compute.rst
"""

import math

from celery import shared_task

from debusine.db.models import Scope, WorkRequest, Worker, WorkerPool

# TODO: Hardcoded estimation of duration for a task, until task-statistics is
#       in place
TASK_DURATION_SECONDS = 10 * 60

# TODO: Hardcoded target latency for a scope, until we can read it from Scope
TARGET_LATENCY_SECONDS = 3600


def terminate_idle(minutes: int = 10) -> bool:
    """
    Find and terminate idle workers.

    :returns: true if idle workers were found
    """
    # List cloud workers that have been idle for more than 10 minutes
    idle_workers = Worker.objects.with_idle_time().filter(
        idle_time__gt=minutes * 60,  # type: ignore[misc]
        worker_pool__isnull=False,
    )
    has_idle = False
    for worker in idle_workers:
        assert worker.worker_pool is not None
        has_idle = True
        worker.worker_pool.terminate_worker(worker)
    return has_idle


class NewWorkerAllocator:
    """Allocate new workers needed to handle the pending load."""

    # NOTE: This is a minimum viable implementation of cloud compute
    # provisioning, intended to be useful until we implement tagged scheduling
    # (#326).
    #
    # The following simplifications are in place:
    # * assume a hardcoded running time for tasks (at least until
    #   task-statistics work is merged)
    # * assume all static workers can handle all tasks
    # * assume all workers take the same time to process a task
    # * limit cloud provisioning to amd64 workers
    # * WorkerPoolLimits.target_max_seconds_per_month is not enforced
    # * ScopeWorkerPoolLimits.target_max_seconds_per_month is not enforced

    def __init__(self) -> None:
        """Prefetch common information from the database."""
        #: Number of available static workers
        self.static_workers_count = Worker.objects.filter(
            worker_pool__isnull=True
        ).count()

    def allocate_workers(
        self, scope: Scope, pool: WorkerPool, amount: int  # noqa: U100
    ) -> int:
        """
        Allocate workers on pool for the given scope.

        The number of workers allocated can be less than amount, or even zero,
        depending on pool availability and quotas.

        :param scope: the scope requesting allocation
        :param pool: the pool used to allocate
        :param amount: the amount of new workers required
        :returns: the amount of workers allocated
        """
        pool_limits = pool.limits_model
        current_worker_count = Worker.objects.filter(worker_pool=pool).count()

        # Enforce max_active_instances
        if pool_limits.max_active_instances is not None:
            available = pool_limits.max_active_instances - current_worker_count
            if available <= 0:
                return 0
            allocate_count = min(amount, available)
        else:
            allocate_count = amount

        pool.launch_workers(allocate_count)
        return allocate_count

    def get_pending_task_duration(self, scope: Scope) -> int:
        """Return the number of pending tasks."""
        return (
            WorkRequest.objects.filter(
                workspace__scope=scope, task_data__host_architecture="amd64"
            ).count()
            * TASK_DURATION_SECONDS
        )

    def compute_workers_required(self, scope: Scope) -> int:
        """
        Compute how many workers can process the scope's pending load.

        This computes the absolute number of workers required to process the
        scope's pending load within the expected latency targets.
        """
        return int(
            math.ceil(
                self.get_pending_task_duration(scope) / TARGET_LATENCY_SECONDS
            )
        )

    def compute_workers_available(self, scope: Scope) -> int:
        """Compute the number of workers currently available to the scope."""
        # Number of workers already available that can process the queue
        count = self.static_workers_count

        # Add instance-wide pool workers
        count += Worker.objects.filter(worker_pool__instance_wide=True).count()

        # Add scope-assigned pool workers
        count += Worker.objects.filter(
            worker_pool__scopeworkerpool__scope=scope
        ).count()

        return count

    def allocation_pools(self, scope: Scope) -> list[WorkerPool]:
        """
        Return the list of pools that can be used to allocate workers.

        The list is ordered by priority, so that allocation can proceed from
        the first element onwwards.
        """
        # Pools in which we can allocate them
        pools: list[WorkerPool] = []

        # Add scope pools by decreasing priority
        pools.extend(
            WorkerPool.objects.filter(scopeworkerpool__scope=scope).order_by(
                "-scopeworkerpool__priority"
            )
        )

        # Add instance-wide pools at the end
        pools.extend(WorkerPool.objects.filter(instance_wide=True))

        return pools

    def process_scope(self, scope: Scope) -> None:
        """Perform allocation for a scope."""
        # Number of workers required to process the queue in time
        workers_required = self.compute_workers_required(scope)

        # Number of workers currently available
        workers_available = self.compute_workers_available(scope)

        # If we have enough workers already, we are done
        if workers_required <= workers_available:
            return

        # Number of workers that we need to allocate
        new_workers_required = workers_required - workers_available

        # Allocate from one pool at a time
        for pool in self.allocation_pools(scope):
            if new_workers_required <= 0:
                break
            allocated = self.allocate_workers(scope, pool, new_workers_required)
            new_workers_required -= allocated


def create_new_workers() -> None:
    """Provision new workers if needed to handle pending load."""
    # NOTE: This is a minimum viable implementation of cloud compute
    # provisioning, intended to be useful until we implement tagged scheduling
    # (#326).
    #
    # The following simplifications are in place:
    # * assume all workers take the same time to process a task
    # * assume scopes' load demands are isolated from each other, which allows
    #   to process each scope's work queue without taking other scopes into
    #   account.
    #   This is not correct with regards to static workers, instance-wide pools
    #   or pools shared by multiple scopes, but in the worst case we
    #   underestimate the number of new workers needed and end up provisioning
    #   some workers again later as queues drain more slowly than estimated.
    #
    #   i.e. if two scopes would each need 15 workers to meet targets and there
    #   are 10 static workers, they'd each provision 5 from pools in this MVP,
    #   while in reality they'd need more because they're both sharing the same
    #   static workers.
    # * see NewWorkerAllocator for more assumptions

    allocator = NewWorkerAllocator()
    for scope in Scope.objects.all():
        allocator.process_scope(scope)


# mypy complains that celery.shared_task is untyped, which is true, but we
# can't fix that here.
@shared_task()  # type: ignore[misc]
def provision() -> None:
    """Provision or terminate workers from pools to handle pending tasks."""
    # NOTE: This is a minimum viable implementation of cloud compute
    # provisioning, intended to be useful until we implement tagged scheduling
    # (#326).
    #
    # The following simplifications are in place:
    #  * do not consider per-scope quotas when terminating workers: only idle
    #    workers are terminated
    #  * see create_new_workers() comments for more assumptions

    if terminate_idle():
        # If workers have been idle for more than 10 minutes, we can assume
        # that we do not have a significant backlog of pending work requests.
        #
        # This may not be true: we may have a pool of idle arm64 workers and a
        # backlog of amd64 tasks. If that is the case, we will catch up with
        # the backlog in the next provision run.
        return

    create_new_workers()
