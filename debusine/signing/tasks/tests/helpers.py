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
from unittest import TestCase, mock

from django.utils import timezone

from debusine.artifacts import LocalArtifact
from debusine.client.debusine import Debusine
from debusine.client.models import (
    ArtifactResponse,
    FileResponse,
    FilesResponseType,
)
from debusine.signing.tasks import BaseSigningTask
from debusine.tasks import inputs
from debusine.tasks.models import BaseDynamicTaskData
from debusine.tasks.tests.helper_mixin import MockTaskDatabase
from debusine.test.test_utils import create_artifact_response
from debusine.utils import calculate_hash, extract_generic_type_arguments


class TaskTestProtocol[TaskClass: BaseSigningTask[Any, Any]](Protocol):
    """Attributes that tests using :py:class:`TaskHelperMixin` must provide."""

    SAMPLE_TASK_DATA: dict[str, Any]
    task_class: type[TaskClass]
    task: TaskClass


class TaskHelperMixin[TaskClass: BaseSigningTask[Any, Any]](TestCase):
    """Helper mixin for Task tests."""

    task_class: type[TaskClass]
    task_db: MockTaskDatabase

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Compute cls.task_class."""
        super().__init_subclass__(**kwargs)

        # The task class used for this test suite, computed by introspecting
        # the type argument used to specialize this generic class.
        [cls.task_class] = extract_generic_type_arguments(cls, TaskHelperMixin)

    @override
    def setUp(self) -> None:
        super().setUp()
        self.example_url = "http://example.org/"
        self.task_db = MockTaskDatabase()
        self.task_data = cast(
            TaskTestProtocol[TaskClass], self
        ).SAMPLE_TASK_DATA.copy()

    @cached_property
    def task(self) -> TaskClass:
        """Return the task being tested."""
        return self.task_class(self.task_data)

    def compute_dynamic_data[DTD: BaseDynamicTaskData](
        self, task: BaseSigningTask[Any, DTD] | None = None
    ) -> DTD:
        """Compute dynamic data for this task."""
        task = task or self.task
        self.task_db.resolve_inputs(task)
        return task.compute_dynamic_data()

    def compute_user_provided_tags[DTD: BaseDynamicTaskData](
        self, task: BaseSigningTask[Any, DTD] | None = None
    ) -> set[str]:
        """Compute the user provided tags for this task."""
        task = task or self.task
        assert self.task_db is not None
        self.task_db.resolve_inputs(task, stage=inputs.Stage.CONFIG)
        return task.compute_user_provided_tags()

    def get_subject[DTD: BaseDynamicTaskData](
        self, task: BaseSigningTask[Any, DTD] | None = None
    ) -> str | None:
        """Compute the subject for this task."""
        task = task or self.task
        assert self.task_db is not None
        self.task_db.resolve_inputs(task, stage=inputs.Stage.CONFIG)
        return task.get_subject()

    def get_configuration_context[DTD: BaseDynamicTaskData](
        self, task: BaseSigningTask[Any, DTD] | None = None
    ) -> str | None:
        """Compute the configuration context for this task."""
        task = task or self.task
        assert self.task_db is not None
        self.task_db.resolve_inputs(task, stage=inputs.Stage.CONFIG)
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
