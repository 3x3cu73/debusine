# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Common test-helper code involving server tasks."""

from typing import Any, cast, override

from debusine.artifacts.models import TaskTypes
from debusine.server.tasks.base import BaseServerTask
from debusine.server.tasks.wait import BaseWaitTask
from debusine.tasks.models import BaseDynamicTaskData, BaseTaskData
from debusine.tasks.tests.helper_mixin import SampleBaseTask, TaskHelperMixin
from debusine.test.django import TestCase


class SampleBaseServerTask[TD: BaseTaskData, DTD: BaseDynamicTaskData](
    SampleBaseTask[TD, DTD], BaseServerTask[TD, DTD]
):
    """Common test implementation of BaseServerTask methods."""


class SampleBaseWaitTask[TD: BaseTaskData, DTD: BaseDynamicTaskData](
    SampleBaseTask[TD, DTD], BaseWaitTask[TD, DTD]
):
    """Common test implementation of BaseWaitTask methods."""


class ServerTaskHelperMixin[TaskClass: BaseServerTask[Any, Any]](
    TaskHelperMixin[TaskClass]
):
    """Helper mixin for server task tests."""

    @override
    def _create_task(self, task_data: dict[str, Any]) -> TaskClass:
        match self.task_class.TASK_TYPE:
            case TaskTypes.SERVER:
                work_request = cast(
                    TestCase, self
                ).playground.create_server_task(
                    task_name=self.task_class.name, task_data=task_data
                )
            case _ as unreachable:
                raise AssertionError(f"Unexpected task type: {unreachable}")
        task = work_request.get_task()
        assert isinstance(task, self.task_class)
        return task
