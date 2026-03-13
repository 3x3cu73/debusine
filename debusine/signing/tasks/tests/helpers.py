# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Helpers for testing signing tasks."""

from functools import cached_property
from pathlib import Path
from typing import Any, Protocol, cast, override
from unittest import mock

from django.utils import timezone

import debusine.tasks.tags as ttags
import debusine.worker.tags as wtags
from debusine.artifacts import LocalArtifact
from debusine.client.debusine import Debusine
from debusine.client.models import (
    ArtifactResponse,
    FileResponse,
    FilesResponseType,
)
from debusine.signing.tasks import BaseSigningTask
from debusine.tasks import inputs
from debusine.tasks.inputs.mock_resolver import MockFieldResolver
from debusine.tasks.models import BaseDynamicTaskData
from debusine.tasks.tests.helpers import TaskTestCase
from debusine.test.test_utils import create_artifact_response
from debusine.utils import calculate_hash


class TaskTestProtocol[TaskClass: BaseSigningTask[Any, Any]](Protocol):
    """Attributes that tests using :py:class:`TaskHelperMixin` must provide."""

    SAMPLE_TASK_DATA: dict[str, Any]
    task_class: type[TaskClass]
    task: TaskClass


class TaskHelperMixin[TaskClass: BaseSigningTask[Any, Any]](
    TaskTestCase[TaskClass]
):
    """Helper mixin for Task tests."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self.example_url = "http://example.org/"
        self.resolver = MockFieldResolver()
        self.task_data = cast(
            TaskTestProtocol[TaskClass], self
        ).SAMPLE_TASK_DATA.copy()

    @cached_property
    def task(self) -> TaskClass:
        """Return the task being tested."""
        return self.task_class(self.task_data)

    def compute_scheduler_tags[DTD: BaseDynamicTaskData](
        self, task: BaseSigningTask[Any, DTD] | None = None
    ) -> tuple[ttags.TaskProvidedTags, wtags.TaskRequiredTags]:
        """Invoke compute_scheduler_tags."""
        task = task or self.task
        self.resolver.resolve_inputs(task, stage=inputs.Stage.PENDING)
        return task.compute_scheduler_tags()

    def compute_dynamic_data[DTD: BaseDynamicTaskData](
        self, task: BaseSigningTask[Any, DTD] | None = None
    ) -> DTD:
        """Compute dynamic data for this task."""
        task = task or self.task
        self.resolver.resolve_inputs(task)
        return task.compute_dynamic_data()

    def get_subject[DTD: BaseDynamicTaskData](
        self, task: BaseSigningTask[Any, DTD] | None = None
    ) -> str | None:
        """Compute the subject for this task."""
        task = task or self.task
        assert self.resolver is not None
        self.resolver.resolve_inputs(task, stage=inputs.Stage.PENDING)
        return task.get_subject()

    def get_configuration_context[DTD: BaseDynamicTaskData](
        self, task: BaseSigningTask[Any, DTD] | None = None
    ) -> str | None:
        """Compute the configuration context for this task."""
        task = task or self.task
        assert self.resolver is not None
        self.resolver.resolve_inputs(task, stage=inputs.Stage.PENDING)
        return task.get_configuration_context()

    def mock_debusine(self, task: BaseSigningTask[Any, Any]) -> Any:
        """Create a Debusine mock and configure a task for it."""
        debusine_mock = mock.create_autospec(spec=Debusine)
        task.configure_server_access(debusine_mock)
        return debusine_mock

    def make_files_response(self, files: dict[str, Path]) -> FilesResponseType:
        """Make a fake files response."""
        return FilesResponseType(
            {
                name: FileResponse(
                    size=path.stat().st_size,
                    checksums={"sha256": calculate_hash(path, "sha256").hex()},
                    type="file",
                    url=self.example_url,
                )
                for name, path in files.items()
            }
        )

    def make_artifact_response(
        self, artifact: LocalArtifact[Any], artifact_id: int
    ) -> ArtifactResponse:
        """Make a fake artifact response."""
        return create_artifact_response(
            id=artifact_id,
            workspace="System",
            category=artifact.category,
            created_at=timezone.now(),
            data=artifact.data.model_dump(),
            download_tar_gz_url=self.example_url,
            files_to_upload=[],
            files=self.make_files_response(artifact.files),
        )

    def assertComputesSchedulerTags(
        self, task: TaskClass | None = None, **kwargs: set[str]
    ) -> None:
        """
        Compute scheduler tags and check that they match the expected values.

        To avoid having to repeat common tags for all tests, this generates two
        expected tag sets with basic values, and lets the user add to them.

        You can specify extra tags to add in arguments named
        ``{provide|require}_{provenance}`` with tag sets to add to the given
        expected tag set.
        """
        task = task or self.task

        expected_provided, expected_required = (
            self._build_expected_tag_candidates(**kwargs)
        )

        provided, required = self.compute_scheduler_tags(task)
        assert provided.sets == expected_provided.sets
        assert required.sets == expected_required.sets
