# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Celery integration for debusine workflow orchestrators."""

import logging

from celery import shared_task

from debusine.db.models import WorkRequest
from debusine.server.workflows.base import orchestrate_workflow
from debusine.tasks.models import TaskTypes

logger = logging.getLogger(__name__)


class WorkflowNotRunning(Exception):
    """We only run running workflows."""


@shared_task
def run_workflow_task(work_request_id: int) -> bool:
    """Run a workflow callback or workflow in Celery."""
    try:
        work_request = WorkRequest.objects.get(pk=work_request_id)
    except WorkRequest.DoesNotExist:
        logger.error("Work request %d does not exist", work_request_id)
        raise

    if work_request.status != WorkRequest.Statuses.RUNNING:
        logger.error(
            "Work request %s is in status %s, not running",
            work_request_id,
            work_request.status,
        )
        raise WorkflowNotRunning

    if (
        work_request.task_type == TaskTypes.WORKFLOW
        and not work_request.is_workflow_root
    ):
        # This task must only be called to populate root workflows.
        # Sub-workflows are populated by their parent workflows instead.
        logger.error(
            "Error running work request %s/%s (%s): must be populated by its "
            "parent workflow instead",
            work_request.task_type,
            work_request.task_name,
            work_request.id,
        )
        work_request.mark_completed(WorkRequest.Results.ERROR)
        return False

    orchestrate_workflow(work_request)
    return True
