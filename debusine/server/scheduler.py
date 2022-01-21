# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Schedule WorkRequests to Workers"""
import logging
from typing import Optional

import django.db
from django.db import transaction

from debusine.db.models import WorkRequest, Worker
from debusine.tasks import Task, TaskConfigError

logger = logging.getLogger(__name__)


def schedule() -> Optional[WorkRequest]:
    """Try to assign a WorkRequest to a Worker.

    It should be called when there are changes on WorkRequests or Workers such
    as new Worker connect, Workers finish a WorkRequest, WorkRequest created,
    etc, in fact any situation where there might be the opportunity that a
    Worker can start working on a WorkRequest.

    Return the scheduled WorkRequest or None if no change has been made.
    """
    available_workers = Worker.objects.waiting_for_work_request()
    pending_work_requests = WorkRequest.objects.pending(exclude_assigned=True)

    for pending_work_request in pending_work_requests:
        for available_worker in available_workers:
            task = Task.class_from_name(pending_work_request.task_name)()

            try:
                task.configure(pending_work_request.task_data)
            except TaskConfigError:
                logger.debug(
                    "[SCHEDULER] TaskConfigError for work_request %s",
                    pending_work_request.id,
                )
                continue

            if task.can_run_on(available_worker.metadata()):
                with transaction.atomic():
                    try:
                        locked_available_worker = (
                            Worker.objects.select_for_update(nowait=True).get(
                                pk=available_worker.pk
                            )
                        )
                    except django.db.DatabaseError:
                        logger.debug(
                            "[SCHEDULER] Failed to lock Worker %s",
                            available_worker,
                        )
                        continue

                    try:
                        locked_pending_work_request = (
                            WorkRequest.objects.select_for_update(
                                nowait=True
                            ).get(pk=pending_work_request.pk)
                        )
                    except django.db.DatabaseError:
                        logger.debug(
                            "[SCHEDULER] Failed to lock WorkRequest %s",
                            pending_work_request,
                        )
                        continue

                    if (
                        locked_pending_work_request.state
                        != WorkRequest.States.PENDING
                    ):  # pragma: no cover
                        # The pending_work_request state changed since the
                        # initial query WorkRequest.objects.pending()
                        # In this case the scheduler() can skip it, it has
                        # already assigned work
                        continue

                    locked_pending_work_request.assign_worker(
                        locked_available_worker
                    )

                    return pending_work_request

    return None
