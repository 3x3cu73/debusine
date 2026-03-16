# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Common test-helper code involving wait tasks."""

from typing import Any

import debusine.tasks.tags as ttags
import debusine.worker.tags as wtags
from debusine.server.tasks.wait import BaseWaitTask
from debusine.tasks.models import BaseDynamicTaskData
from debusine.tasks.tests.helper_mixin import TaskTestCase
from debusine.test.django import TestCase


class WaitTaskTestCase[TaskClass: BaseWaitTask[Any, Any]](
    TaskTestCase[TaskClass], TestCase
):
    """Common base for wait task tests."""

    task: TaskClass

    def compute_scheduler_tags(
        self, task: TaskClass | None = None
    ) -> tuple[ttags.TaskProvidedTags, wtags.TaskRequiredTags]:
        """Invoke compute_scheduler_tags."""
        task = task or self.task
        return task.compute_scheduler_tags()

    def compute_dynamic_data[DTD: BaseDynamicTaskData](
        self, task: BaseWaitTask[Any, DTD] | None = None
    ) -> DTD:
        """Compute dynamic data for this task."""
        task = task or self.task
        return task.compute_dynamic_data()

    def assertComputesSchedulerTags(
        self, task: TaskClass | None = None, **kwargs: set[str]
    ) -> None:
        """
        Compute scheduler tags and check that they match the expected values.

        To avoid having to repeat common tags for all tests, this generates two
        expected tag sets with basic value.

        You can specify extra tags to add in arguments named
        ``{provide|require}_{provenance}`` with tag sets to add to the given
        expected tag set.
        """
        task = task or self.task
        wr = task.work_request
        workspace = wr.workspace

        expected_provided, expected_required = (
            self._build_expected_tag_candidates(**kwargs)
        )

        expected_provided.add(
            ttags.ProvenanceProvided.SYSTEM,
            {
                ttags.SCOPE_PREFIX + workspace.scope.name,
                ttags.WORKSPACE_PREFIX
                + f"{workspace.scope.name}:{workspace.name}",
            },
        )
        expected_required.add(
            wtags.ProvenanceRequired.SYSTEM, {wtags.WORKER_TYPE_NOT_ASSIGNABLE}
        )

        provided, required = self.compute_scheduler_tags(task)
        assert provided.sets == expected_provided.sets
        assert required.sets == expected_required.sets
