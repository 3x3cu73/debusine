# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for TaskDatabase with db access."""

from typing import ClassVar
from unittest import mock

from django.conf import settings

from debusine.artifacts.models import (
    BareDataCategory,
    CollectionCategory,
    DebusineTaskConfiguration,
)
from debusine.db.models import (
    Artifact,
    Collection,
    CollectionItem,
    TaskDatabase,
    WorkRequest,
)
from debusine.db.playground import scenarios
from debusine.server.collections.debusine_task_configuration import (
    DebusineTaskConfigurationManager,
)
from debusine.tasks import TaskConfigError
from debusine.tasks.models import SbuildDynamicData, TaskTypes
from debusine.test.django import TestCase


class TaskConfigTestCase(TestCase):
    """Base class for tests that apply task configuration."""

    scenario = scenarios.DefaultContext()
    config_collection: ClassVar[Collection]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        cls.config_collection = cls.playground.create_collection(
            "test", CollectionCategory.TASK_CONFIGURATION
        )

    @classmethod
    def _add_config(cls, entry: DebusineTaskConfiguration) -> CollectionItem:
        """Add a config entry to config_collection."""
        manager = DebusineTaskConfigurationManager(
            collection=cls.config_collection
        )
        return manager.add_bare_data(
            BareDataCategory.TASK_CONFIGURATION,
            user=cls.scenario.user,
            data=entry,
        )


class ConfigureTests(TaskConfigTestCase):
    """test :py:meth:`TaskDatabase.configure`."""

    environment: ClassVar[Artifact]
    source: ClassVar[Artifact]
    work_request: ClassVar[WorkRequest]
    task_database: ClassVar[TaskDatabase]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        environment_item = cls.playground.create_debian_environment()
        assert environment_item.artifact is not None
        cls.environment = environment_item.artifact
        cls.source = cls.playground.create_source_artifact()
        cls.work_request = cls.playground.create_sbuild_work_request(
            source=cls.source, environment=cls.environment, architecture="amd64"
        )
        cls.work_request.task_data["task_configuration"] = (
            "test@debusine:task-configuration"
        )
        cls.work_request.save()
        cls.task_database = TaskDatabase(cls.work_request)

    def test_no_task_config(self) -> None:
        """Test without configuration to apply."""
        task_data = {
            "backend": "unshare",
            "build_components": ["any"],
            "environment": self.environment.pk,
            "host_architecture": "amd64",
            "input": {"source_artifact": self.source.pk},
            "task_configuration": "test@debusine:task-configuration",
        }
        task = self.work_request.get_task()
        self.task_database.configure(task)
        # The blueprint does not set this in the task, only in the work_request
        self.assertIsNone(task.dynamic_data)
        self.work_request.refresh_from_db()
        self.assertEqual(self.work_request.task_data, task_data)
        self.assertEqual(self.work_request.configured_task_data, task_data)
        self.assertEqual(
            self.work_request.dynamic_task_data,
            {
                "binnmu_maintainer": (
                    f"Debusine <noreply@{settings.DEBUSINE_FQDN}>"
                ),
                "configuration_context": "bookworm",
                "environment_id": self.environment.pk,
                "input_extra_binary_artifacts_ids": [],
                "input_source_artifact_id": self.source.pk,
                "runtime_context": "any:amd64:amd64",
                "subject": "hello",
                "task_configuration_id": self.config_collection.pk,
            },
        )

    def test_with_task_config(self) -> None:
        """Test with overrides to apply."""
        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER,
            task_name="sbuild",
            subject="hello",
            default_values={"host_architecture": "arm64"},
            override_values={"build_profiles": ["nodoc"]},
        )
        self._add_config(entry)

        task_data = {
            "backend": "unshare",
            "build_components": ["any"],
            "environment": self.environment.pk,
            "host_architecture": "amd64",
            "input": {"source_artifact": self.source.pk},
            "task_configuration": "test@debusine:task-configuration",
        }
        task = self.work_request.get_task()
        self.task_database.configure(task)
        # The blueprint does not set this in the task, only in the work_request
        self.assertIsNone(task.dynamic_data)
        self.work_request.refresh_from_db()
        # Configured task data is not reflected in work_request.task_data
        self.assertEqual(self.work_request.task_data, task_data)
        # It is found in configured_task_data
        self.assertEqual(
            self.work_request.configured_task_data,
            task_data | {"build_profiles": ["nodoc"]},
        )
        # It also affects dynamic_task_data
        self.assertEqual(
            self.work_request.dynamic_task_data,
            {
                "binnmu_maintainer": (
                    f"Debusine <noreply@{settings.DEBUSINE_FQDN}>"
                ),
                "configuration_context": "bookworm",
                "environment_id": self.environment.pk,
                "input_extra_binary_artifacts_ids": [],
                "input_source_artifact_id": self.source.pk,
                # This is None because task-configuration has set
                # build_profiles to nodoc
                "runtime_context": None,
                "subject": "hello",
                "task_configuration_id": self.config_collection.pk,
            },
        )

    def test_apply_defaults(self) -> None:
        """Test with defaults to apply."""
        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER,
            task_name="sbuild",
            subject="hello",
            default_values={
                "binnmu": {"changelog": "", "suffix": "+b1"},
                "build_profiles": ["nodoc"],
            },
        )
        self._add_config(entry)

        # Explicitly set to None
        self.work_request.task_data["build_profiles"] = None
        self.work_request.save()

        task = self.work_request.get_task()
        self.task_database.configure(task)
        # The blueprint does not set this in the task, only in the work_request
        self.assertIsNone(task.dynamic_data)
        self.work_request.refresh_from_db()
        # Configured task data is not reflected in work_request.task_data
        self.assertEqual(
            self.work_request.task_data,
            {
                "backend": "unshare",
                "build_components": ["any"],
                "build_profiles": None,
                "environment": self.environment.pk,
                "host_architecture": "amd64",
                "input": {"source_artifact": self.source.pk},
                "task_configuration": "test@debusine:task-configuration",
            },
        )
        # It is found in configured_task_data
        self.assertEqual(
            self.work_request.configured_task_data,
            {
                "backend": "unshare",
                "binnmu": {"changelog": "", "suffix": "+b1"},
                "build_components": ["any"],
                "build_profiles": ["nodoc"],
                "environment": self.environment.pk,
                "host_architecture": "amd64",
                "input": {"source_artifact": self.source.pk},
                "task_configuration": "test@debusine:task-configuration",
            },
        )
        # It also affects dynamic_task_data
        self.assertEqual(
            self.work_request.dynamic_task_data,
            {
                "binnmu_maintainer": (
                    f"Debusine <noreply@{settings.DEBUSINE_FQDN}>"
                ),
                "configuration_context": "bookworm",
                "environment_id": self.environment.pk,
                "input_extra_binary_artifacts_ids": [],
                "input_source_artifact_id": self.source.pk,
                # This is None because task-configuration has set
                # build_profiles to nodoc
                "runtime_context": None,
                "subject": "hello",
                "task_configuration_id": self.config_collection.pk,
            },
        )

    def test_invalid_config(self) -> None:
        """Test with invalid configuration data."""
        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER,
            task_name="sbuild",
            subject="hello",
            default_values={"invalid": True},
        )
        self._add_config(entry)

        task = self.work_request.get_task()
        with self.assertRaisesRegex(
            TaskConfigError,
            r"(?s)Configured task data is invalid.+extra fields not permitted",
        ):
            self.task_database.configure(task)

    def test_dynamic_task_data_none(self) -> None:
        """Test with empty dynamic task data after config."""
        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER,
            task_name="sbuild",
            subject="hello",
        )
        self._add_config(entry)

        task = self.work_request.get_task()
        with mock.patch(
            "debusine.tasks.sbuild.Sbuild.compute_dynamic_data",
            side_effect=[
                SbuildDynamicData(
                    subject="hello",
                    configuration_context=None,
                    input_source_artifact_id=self.source.pk,
                ),
                None,
            ],
        ):
            self.task_database.configure(task)
        # The blueprint does not set this in the task, only in the work_request
        self.assertIsNone(task.dynamic_data)
        self.work_request.refresh_from_db()
        # Configured task data is not reflected in work_request.task_data
        self.assertEqual(
            self.work_request.task_data,
            {
                "backend": "unshare",
                "build_components": ["any"],
                "environment": self.environment.pk,
                "host_architecture": "amd64",
                "input": {"source_artifact": self.source.pk},
                "task_configuration": "test@debusine:task-configuration",
            },
        )
        # It is found in configured_task_data
        self.assertEqual(
            self.work_request.configured_task_data,
            {
                "backend": "unshare",
                "build_components": ["any"],
                "environment": self.environment.pk,
                "host_architecture": "amd64",
                "input": {"source_artifact": self.source.pk},
                "task_configuration": "test@debusine:task-configuration",
            },
        )
        # It also affects dynamic_task_data
        self.assertIsNone(self.work_request.dynamic_task_data)
