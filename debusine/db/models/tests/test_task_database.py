# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for TaskDatabase with db access."""

import unittest
from typing import Any, ClassVar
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
        """Add a sample user to the test fixture."""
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


class TaskDatabaseTests(TaskConfigTestCase):
    """Tests for the TaskDatabase class."""

    def test_lookup_config_by_name_successful(self) -> None:
        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER, task_name="noop"
        )
        self._add_config(entry)
        self.assertEqual(
            TaskDatabase._lookup_config_by_name(
                self.config_collection, entry.name()
            ),
            entry,
        )

    def test_lookup_config_by_name_missing(self) -> None:
        """Lookup returns None if the named item does not exist."""
        self.assertIsNone(
            TaskDatabase._lookup_config_by_name(
                self.config_collection, "Worker:noop::"
            )
        )

    def test_lookup_config_by_name_corrupted(self) -> None:
        """Lookup raises if the item contains invalid data."""
        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER, task_name="noop"
        )
        item = self._add_config(entry)
        item.data["invalid_field"] = "value"
        item.save()
        with self.assertRaisesRegex(
            TaskConfigError,
            r"(?s)debusine:task-configuration item does not validate"
            r".+extra fields not permitted",
        ):
            TaskDatabase._lookup_config_by_name(
                self.config_collection, entry.name()
            )

    def test_lookup_templates_empty(self) -> None:
        """Lookup templates with use_templates is empty."""
        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER, task_name="noop"
        )
        self.assertEqual(
            list(TaskDatabase._lookup_templates(self.config_collection, entry)),
            [],
        )

    def test_lookup_templates_missing_item(self) -> None:
        """Lookup templates with use_templates is empty."""
        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER,
            task_name="noop",
            use_templates=["missing"],
        )
        with self.assertRaisesRegex(
            TaskConfigError,
            r"Worker:noop:: references missing template 'missing'",
        ):
            list(TaskDatabase._lookup_templates(self.config_collection, entry))

    def test_lookup_templates_found(self) -> None:
        """Lookup templates with one template."""
        template = DebusineTaskConfiguration(
            template="template",
        )
        self._add_config(template)

        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER,
            task_name="noop",
            use_templates=["template"],
        )
        self.assertEqual(
            list(TaskDatabase._lookup_templates(self.config_collection, entry)),
            [template],
        )

    def test_lookup_templates_diamond(self) -> None:
        """Lookup templates with a diamond dependency."""
        base = DebusineTaskConfiguration(
            template="base",
        )
        self._add_config(base)
        a = DebusineTaskConfiguration(template="a", use_templates=["base"])
        self._add_config(a)
        b = DebusineTaskConfiguration(template="b", use_templates=["base"])
        self._add_config(b)
        ab = DebusineTaskConfiguration(template="ab", use_templates=["a", "b"])
        self._add_config(ab)

        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER,
            task_name="noop",
            use_templates=["ab"],
        )
        self.assertEqual(
            list(TaskDatabase._lookup_templates(self.config_collection, entry)),
            [base, a, base, b, ab],
        )

    def test_lookup_templates_cycle(self) -> None:
        """Lookup templates with a dependency cycle."""
        a = DebusineTaskConfiguration(template="a", use_templates=["b"])
        self._add_config(a)
        b = DebusineTaskConfiguration(template="b", use_templates=["a"])
        self._add_config(b)

        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER,
            task_name="noop",
            use_templates=["a"],
        )
        with self.assertRaisesRegex(
            TaskConfigError,
            r"template:b: template lookup cycle detected: a→b→a",
        ):
            list(TaskDatabase._lookup_templates(self.config_collection, entry))

    def test_list_configuration_no_templates(self) -> None:
        """list_configuration with no templates."""
        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER, task_name="noop"
        )
        self._add_config(entry)
        self.assertEqual(
            list(
                TaskDatabase._list_configuration(
                    self.config_collection, entry.name()
                )
            ),
            [entry],
        )

    def test_list_configuration_missing_item(self) -> None:
        """list_configuration with a missing names yields no entries."""
        self.assertEqual(
            list(
                TaskDatabase._list_configuration(
                    self.config_collection, "Worker:noop::"
                )
            ),
            [],
        )

    def test_list_configuration_templates_first(self) -> None:
        """list_configuration yields templates before items."""
        a = DebusineTaskConfiguration(
            template="a",
        )
        entry = DebusineTaskConfiguration(
            task_type=TaskTypes.WORKER,
            task_name="noop",
            use_templates=["a"],
        )
        self._add_config(entry)
        with mock.patch(
            "debusine.db.models.task_database.TaskDatabase._lookup_templates",
            return_value=iter((a, a, a)),
        ):
            self.assertEqual(
                list(
                    TaskDatabase._list_configuration(
                        self.config_collection, entry.name()
                    )
                ),
                [a, a, a, entry],
            )


class ConfigureOnServerTests(TaskConfigTestCase):
    """Test the full path of configuring tasks."""

    environment: ClassVar[Artifact]
    source: ClassVar[Artifact]
    work_request: ClassVar[WorkRequest]
    task_database: ClassVar[TaskDatabase]

    @classmethod
    def setUpTestData(cls) -> None:
        """Add a sample user to the test fixture."""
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
        task = self.work_request.get_task()
        task.configure_on_server(self.task_database)
        # The blueprint does not set this in the task, only in the work_request
        self.assertIsNone(task.dynamic_data)
        self.work_request.refresh_from_db()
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
        self.assertEqual(
            self.work_request.dynamic_task_data,
            {
                "binnmu_maintainer": (
                    f"Debusine <noreply@{settings.DEBUSINE_FQDN}>"
                ),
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

        task = self.work_request.get_task()
        task.configure_on_server(self.task_database)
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
        task.configure_on_server(self.task_database)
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
                'binnmu': {'changelog': '', 'suffix': '+b1'},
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
            task.configure_on_server(self.task_database)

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
            task.configure_on_server(self.task_database)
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


class TaskDatabaseBuildConfigurationTests(unittest.TestCase):
    """Test TaskDatase._build_configuration."""

    def entry(
        self, name: str = "test", **kwargs: Any
    ) -> DebusineTaskConfiguration:
        return DebusineTaskConfiguration(template=name, **kwargs)

    def test_empty(self) -> None:
        """Run with no entries."""
        self.assertEqual(TaskDatabase._build_configuration(()), ({}, {}))

    def test_one(self) -> None:
        """Run with one entry."""
        entry = self.entry(
            delete_values=["val0"],
            default_values={"val1": 1},
            override_values={"val2": 2},
            lock_values=["val3"],
        )
        self.assertEqual(
            TaskDatabase._build_configuration([entry]),
            ({"val1": 1}, {"val2": 2}),
        )

    def test_default_and_override(self) -> None:
        """Run with one entry with same default and override keys."""
        entry = self.entry(
            default_values={"val1": 1},
            override_values={"val1": 11},
        )
        self.assertEqual(
            TaskDatabase._build_configuration([entry]),
            ({"val1": 1}, {"val1": 11}),
        )

    def test_stack(self) -> None:
        """Run with two entries."""
        entry1 = self.entry(
            default_values={"val1": 1, "base1": 1},
            override_values={"val1": 2, "base2": 2},
        )
        entry2 = self.entry(
            default_values={"val1": 11},
            override_values={"val1": 22},
        )
        self.assertEqual(
            TaskDatabase._build_configuration([entry1, entry2]),
            ({"val1": 11, "base1": 1}, {"val1": 22, "base2": 2}),
        )

    def test_delete_values(self) -> None:
        """Test delete_values."""
        entry1 = self.entry(
            default_values={"val1": 1, "val2": 2},
            override_values={"val1": 11, "val2": 22},
        )
        entry2 = self.entry(
            delete_values=["val1"],
        )
        self.assertEqual(
            TaskDatabase._build_configuration([entry1, entry2]),
            ({"val2": 2}, {"val2": 22}),
        )

    def test_delete_and_set_values(self) -> None:
        """Test deleting and then setting values."""
        entry1 = self.entry(
            default_values={"val1": 1, "val2": 2},
            override_values={"val1": 11, "val2": 22},
        )
        entry2 = self.entry(
            delete_values=["val1"],
            default_values={"val1": 111},
            override_values={"val1": 112},
        )
        self.assertEqual(
            TaskDatabase._build_configuration([entry1, entry2]),
            ({"val1": 111, "val2": 2}, {"val1": 112, "val2": 22}),
        )

    def test_lock_values(self) -> None:
        """Test locked_values."""
        entry1 = self.entry(
            default_values={"val1": 1, "val2": 2},
            override_values={"val1": 11, "val2": 22},
            lock_values=["val1"],
        )
        entry2 = self.entry(
            delete_values=["val1", "val2"],
            default_values={"val1": 111, "val3": 3},
            override_values={"val1": 112, "val3": 33},
        )
        self.assertEqual(
            TaskDatabase._build_configuration([entry1, entry2]),
            ({"val1": 1, "val3": 3}, {"val1": 11, "val3": 33}),
        )
