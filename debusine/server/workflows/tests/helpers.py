# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Common test-helper code involving workflows."""

from collections.abc import Generator
from contextlib import contextmanager
from typing import TypeVar

from django.test import override_settings

from debusine.artifacts.models import DebianSourcePackage, TaskTypes
from debusine.client.models import LookupChildType
from debusine.db.models import Artifact, WorkRequest
from debusine.server.collections.lookup import lookup_single
from debusine.server.scheduler import schedule
from debusine.server.workflows import Workflow
from debusine.server.workflows.models import (
    BaseWorkflowData,
    SbuildWorkflowData,
)
from debusine.tasks.models import BaseDynamicTaskData
from debusine.tasks.tests.helper_mixin import SampleBaseTask
from debusine.test.django import TestCase

WD = TypeVar("WD", bound=BaseWorkflowData)
DTD = TypeVar("DTD", bound=BaseDynamicTaskData)


class SampleWorkflow(Workflow[WD, DTD], SampleBaseTask[WD, DTD]):
    """Common test implementation of Workflow methods."""


class WorkflowTestBase(TestCase):
    """Base class for workflow tests."""

    @contextmanager
    def schedule_and_run(self) -> Generator[list[WorkRequest]]:
        """
        Run the scheduler and any resulting Celery callbacks.

        Yields the list of Celery callbacks so that the caller can assert
        things about them before they are run.
        """
        with self.captureOnCommitCallbacks() as on_commit:
            yield schedule()
        with override_settings(CELERY_TASK_ALWAYS_EAGER=True):
            for callback in on_commit:
                callback()

    def schedule_and_run_workflow_callback(self, parent: WorkRequest) -> None:
        """
        Run the scheduler and a workflow callback.

        :param parent: Expect the workflow callback to be a child of this
          workflow.
        """
        with self.schedule_and_run() as [work_request]:
            self.assertEqual(work_request.task_type, TaskTypes.INTERNAL)
            self.assertEqual(work_request.task_name, "workflow")
            self.assertEqual(work_request.parent, parent)

    def schedule_and_run_workflow(self, workflow: WorkRequest) -> None:
        """
        Run the scheduler and a workflow.

        :param workflow: Expect this workflow to be scheduled.
        """
        with self.schedule_and_run() as work_requests:
            self.assertIn(workflow, work_requests)

    def simulate_sbuild_workflow_completion(
        self, sbuild_workflow: WorkRequest, only_architecture: str | None = None
    ) -> dict[str, list[Artifact]]:
        """
        Simulate completion of an sbuild workflow.

        :param sbuild_workflow: The workflow to complete.
        :param only_architecture: If given, only complete the sbuild task
          for this architecture.
        :return: A dictionary mapping architectures to the artifacts created
          for them.
        """
        sbuild_workflow_data = SbuildWorkflowData(**sbuild_workflow.task_data)
        source_artifact = lookup_single(
            sbuild_workflow_data.input.source_artifact,
            sbuild_workflow.workspace,
            user=sbuild_workflow.created_by,
            workflow_root=sbuild_workflow.get_workflow_root(),
            expect_type=LookupChildType.ARTIFACT,
        ).artifact
        source_data = source_artifact.create_data()
        assert isinstance(source_data, DebianSourcePackage)
        binaries: dict[str, list[Artifact]] = {}
        for sbuild in sbuild_workflow.children.filter(
            task_type=TaskTypes.WORKER,
            task_name="sbuild",
            workflow_data_json__step__startswith="build-",
        ).order_by("workflow_data_json__step"):
            assert sbuild.workflow_data.step is not None
            arch = sbuild.workflow_data.step.removeprefix("build-")
            if only_architecture is not None and arch != only_architecture:
                continue
            sbuild = sbuild_workflow.children.get(
                task_type=TaskTypes.WORKER,
                task_name="sbuild",
                workflow_data_json__step=f"build-{arch}",
            )
            upload = self.playground.create_upload_artifacts(
                src_name=source_data.name,
                version=source_data.version,
                binary=True,
                source=False,
                bin_architecture=arch,
                section="misc",
                workspace=sbuild.workspace,
                work_request=sbuild,
            )
            binaries[arch] = upload.binaries
            self.assertTrue(sbuild.mark_completed(WorkRequest.Results.SUCCESS))
        return binaries
