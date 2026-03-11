# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the base DBTask classes."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar, cast, override
from unittest import mock

import debusine.tasks.tags as ttags
import debusine.worker.tags as wtags
from debusine.artifacts.models import TaskTypes, WorkRequestResults
from debusine.db.models import WorkRequest
from debusine.db.models.tasks import DBTask, DBWorkerProxyTask
from debusine.db.playground import scenarios
from debusine.server.collections.debusine_task_configuration import Changes
from debusine.server.tags import Tagset
from debusine.tasks import BaseExternalTask, TaskConfigError
from debusine.tasks.models import BaseDynamicTaskData, BaseTaskData
from debusine.tasks.tests.helper_mixin import SampleBaseExternalTask
from debusine.test.django import TestCase, preserve_db_task_registry
from debusine.test.test_utils import preserve_task_registry


class DBTaskTests(TestCase):
    """Tests for :py:class:`DBTask`."""

    scenario = scenarios.DefaultContext()

    @preserve_db_task_registry()
    def make_concrete_dbtask(self) -> DBTask[BaseTaskData, BaseDynamicTaskData]:
        """Instantiate a concrete instance of DBTask."""

        class ConcreteDBTask(DBTask[BaseTaskData, BaseDynamicTaskData]):
            """Concrete implementation of DBTask."""

            TASK_TYPE = TaskTypes.WORKER
            TASK_VERSION = 1

            @override
            def get_user_provided_tags(self) -> set[str]:
                raise NotImplementedError()

            @override
            def get_task_configuration_subject_context(
                self,
            ) -> tuple[str | None, str | None]:
                return None, None

            @override
            def compute_dynamic_data(self) -> BaseDynamicTaskData:
                raise NotImplementedError()

            @override
            def _execute(self) -> WorkRequestResults:
                raise NotImplementedError()

        work_request = self.playground.create_worker_task(
            task_name="concretedbtask"
        )
        return work_request.get_task()

    def test_is_valid_task_name(self) -> None:
        self.assertTrue(DBTask.is_valid_task_name(TaskTypes.WORKER, "sbuild"))

    def test_is_valid_task_name_case_insensitive(self) -> None:
        self.assertTrue(DBTask.is_valid_task_name(TaskTypes.WORKER, "Sbuild"))

    def test_is_valid_task_name_invalid_type(self) -> None:
        self.assertFalse(
            DBTask.is_valid_task_name(
                cast(TaskTypes, "does-not-exist"), "sbuild"
            )
        )

    def test_is_valid_task_name_invalid(self) -> None:
        self.assertFalse(
            DBTask.is_valid_task_name(TaskTypes.WORKER, "not_a_real_task")
        )

    def test_task_names_worker(self) -> None:
        task_names = DBTask.task_names(TaskTypes.WORKER)
        self.assertGreater(len(task_names), 0)
        self.assertIn("noop", task_names)

    def test_worker_task_names(self) -> None:
        task_names = DBTask.worker_task_names()
        self.assertGreater(len(task_names), 0)
        self.assertIn("noop", task_names)

    def test_is_worker_task(self) -> None:
        self.assertTrue(DBTask.is_worker_task("noop"))

    def test_is_worker_task_false(self) -> None:
        self.assertFalse(DBTask.is_worker_task("nonexistent"))

    def test_class_for_name_invalid_type(self) -> None:
        with self.assertRaisesRegex(
            ValueError, "'not-existing-type' is not a registered task type"
        ):
            DBTask.class_from_name(
                cast(TaskTypes, "not-existing-type"), "non-existing-class"
            )

    def test_class_for_name_sbuild(self) -> None:
        self.assertEqual(
            DBTask.class_from_name(TaskTypes.WORKER, 'sBuIlD').name, "sbuild"
        )

    def test_class_for_name_no_class(self) -> None:
        with self.assertRaisesRegex(
            ValueError,
            "'non-existing-class' is not a registered Worker task_name",
        ):
            DBTask.class_from_name(TaskTypes.WORKER, 'non-existing-class')

    def test_compute_system_required_tags(self) -> None:
        task = self.make_concrete_dbtask()
        self.assertCountEqual(
            task.compute_system_required_tags(),
            {
                wtags.WORKER_TYPE_EXTERNAL,
                wtags.TASK_PREFIX
                + f"{task.TASK_TYPE.lower()}:concretedbtask:version:1",
            },
        )

    def test_compute_system_provided_tags(self) -> None:
        self.playground.create_group("test", [self.scenario.user])
        self.playground.create_group(
            "test", [self.scenario.user], workspace=self.scenario.workspace
        )
        task = self.make_concrete_dbtask()
        ws = self.scenario.workspace
        self.assertCountEqual(
            task.compute_system_provided_tags(),
            [
                ttags.SCOPE_PREFIX + ws.scope.name,
                ttags.WORKSPACE_PREFIX + f"{ws.scope.name}:{ws.name}",
                ttags.GROUP_PREFIX + f"{ws.scope.name}::test",
                ttags.GROUP_PREFIX + f"{ws.scope.name}:{ws.name}:test",
            ],
        )

    def test_compute_tagsets(self) -> None:
        task = self.make_concrete_dbtask()
        for (
            provided,
            required,
            expected_provided,
            expected_required,
        ) in (
            ({}, {}, [], []),
            (
                {
                    "system": {
                        ttags.GROUP_PREFIX + "group",
                        ttags.SCOPE_PREFIX + "scope",
                        ttags.WORKSPACE_PREFIX + "scope:workspace",
                    },
                },
                {"system": {wtags.CAP_PREFIX + "test"}},
                [
                    ttags.GROUP_PREFIX + "group",
                    ttags.SCOPE_PREFIX + "scope",
                    ttags.WORKSPACE_PREFIX + "scope:workspace",
                ],
                [wtags.CAP_PREFIX + "test"],
            ),
            (
                {
                    "system": {ttags.SOURCE_PACKAGE_PREFIX + "test"},
                    "user": {
                        ttags.GROUP_PREFIX + "group",
                        ttags.SCOPE_PREFIX + "scope",
                        ttags.WORKSPACE_PREFIX + "scope:workspace",
                    },
                },
                {},
                [ttags.SOURCE_PACKAGE_PREFIX + "test"],
                [],
            ),
            (
                {"system": {"a", "c", "b"}, "user": {"d", "c", "e"}},
                {"system": {"f", "e", "d"}},
                ["a", "b", "c", "d", "e"],
                ["d", "e", "f"],
            ),
        ):
            with (
                self.subTest(
                    system_provided=str(provided),
                    system_required=str(required),
                ),
                mock.patch.object(
                    task,
                    "compute_system_provided_tags",
                    return_value=provided.get("system", set()),
                ),
                mock.patch.object(
                    task,
                    "get_user_provided_tags",
                    return_value=provided.get("user", set()),
                ),
                mock.patch.object(
                    task,
                    "compute_system_required_tags",
                    return_value=required.get("system", set()),
                ),
            ):
                task.apply_task_configuration()
                self.assertEqual(
                    task.work_request.scheduler_tags_provided, expected_provided
                )
                self.assertEqual(
                    task.work_request.scheduler_tags_required, expected_required
                )


class DBProxyTaskTests(TestCase):
    """Tests for :py:class:`DBProxyTask`."""

    @preserve_task_registry()
    @preserve_db_task_registry()
    def test_populate_task_registry(self) -> None:
        # samplebaseexternaltask does not exist
        self.assertNotIn(
            "sampleexternaltask",
            BaseExternalTask._sub_tasks[TaskTypes.WORKER],
        )
        self.assertNotIn(
            "sampleexternaltask", DBTask._sub_tasks[TaskTypes.WORKER]
        )

        class SampleExternalTask(
            SampleBaseExternalTask[BaseTaskData, BaseDynamicTaskData],
        ):
            """Sample class to test BaseExternalTask class."""

            @override
            def run(self, execute_directory: Path) -> WorkRequestResults:
                """Unused abstract method from BaseExternalTask."""
                raise NotImplementedError()

        # samplebaseexternaltask is registered with BaseExternalTask only
        self.assertIn(
            "sampleexternaltask",
            BaseExternalTask._sub_tasks[TaskTypes.WORKER],
        )
        self.assertNotIn(
            "sampleexternaltask", DBTask._sub_tasks[TaskTypes.WORKER]
        )

        DBWorkerProxyTask.populate_task_registry()

        # samplebaseexternaltask is registered with BaseExternalTask and DBTask
        self.assertIn(
            "sampleexternaltask",
            BaseExternalTask._sub_tasks[TaskTypes.WORKER],
        )
        self.assertIn("sampleexternaltask", DBTask._sub_tasks[TaskTypes.WORKER])

    def test_get_provided_worker_tags(self) -> None:
        external_worker_get_tags = self.enterContext(
            self.spy("debusine.tasks.sbuild.Sbuild.get_provided_worker_tags")
        )
        self.mock_is_command_available({"sbuild": False})
        sbuild_task_cls = DBTask.class_from_name(TaskTypes.WORKER, "sbuild")
        self.assertEqual(
            sbuild_task_cls.get_provided_worker_tags(),
            {
                wtags.TASK_PREFIX
                + f"{sbuild_task_cls.TASK_TYPE.lower()}:{sbuild_task_cls.name}"
                f":version:{sbuild_task_cls.TASK_VERSION}",
            },
        )
        external_worker_get_tags.assert_called_once_with()

    def test_compute_system_required_tags(self) -> None:
        work_request = self.playground.create_worker_task(task_name="noop")
        task = work_request.get_task()
        with (
            mock.patch(
                "debusine.db.models.tasks.DBTask.compute_system_required_tags",
                return_value={"db"},
            ),
            mock.patch(
                "debusine.tasks.BaseExternalTask.compute_system_required_tags",
                return_value={"base"},
            ),
        ):
            self.assertCountEqual(
                task.compute_system_required_tags(), {"db", "base"}
            )


class ApplyTaskConfigurationTests(TestCase):
    """test :py:meth:`DBTask.apply_task_configuration`."""

    scenario = scenarios.DefaultContext()

    work_request: ClassVar[WorkRequest]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        environment_item = cls.playground.create_debian_environment()
        assert environment_item.artifact is not None
        environment = environment_item.artifact
        source = cls.playground.create_source_artifact()
        cls.work_request = cls.playground.create_sbuild_work_request(
            source=source, environment=environment, architecture="amd64"
        )
        cls.work_request.task_data["task_configuration"] = (
            "test@debusine:task-configuration"
        )
        cls.work_request.save()

    @override
    def setUp(self) -> None:
        super().setUp()
        self.apply_configuration = self.enterContext(
            mock.patch(
                "debusine.server.collections.debusine_task_configuration"
                ".apply_configuration"
            )
        )
        self.sample_task_data = self.work_request.task_data.copy()
        self.sample_dynamic_data = {
            "input_source_artifact_id": 1,
            "input_extra_binary_artifacts_ids": [],
            "binnmu_maintainer": None,
        }
        self.provide_tags: set[str] = {"provided"}
        self.require_tags: set[str] = {"required"}

    def patch_task[T: DBTask[Any, Any]](self, task: T) -> T:
        """Mock relevant methods called by apply_task_configuration."""
        self.prepare_for_configuration = self.enterContext(
            mock.patch.object(task, "prepare_for_configuration")
        )
        self.lookup_task_configuration_collection = self.enterContext(
            mock.patch.object(
                task,
                "_lookup_task_configuration_collection",
                return_value="COLLECTION PLACEHOLDER",
            )
        )
        self.get_task_configuration_subject_context = self.enterContext(
            mock.patch.object(
                task,
                "get_task_configuration_subject_context",
                return_value=("subject", "context"),
            )
        )

        def mock_compute_scheduler_tags(
            *, provided: Tagset, required: Tagset
        ) -> None:
            provided.tags = self.provide_tags
            required.tags = self.require_tags

        self.compute_scheduler_tags = self.enterContext(
            mock.patch.object(
                task,
                "compute_scheduler_tags",
                side_effect=mock_compute_scheduler_tags,
            )
        )
        return task

    def get_task(self) -> DBTask[Any, Any]:
        return self.patch_task(self.work_request.get_task())

    def assertConfigured(
        self, task: DBTask[Any, Any], with_task_config: bool = True
    ) -> None:
        """The task has been configured."""
        self.prepare_for_configuration.assert_called_once()
        self.lookup_task_configuration_collection.assert_called_once()
        if with_task_config:
            self.apply_configuration.assert_called_once_with(
                self.work_request.task_data,
                self.lookup_task_configuration_collection.return_value,
                task,
            )
        else:
            self.apply_configuration.assert_not_called()
        self.compute_scheduler_tags.assert_called_once()

        self.assertIsNotNone(self.work_request.configured_task_data)
        self.assertEqual(
            self.work_request.scheduler_tags_provided, sorted(self.provide_tags)
        )
        self.assertEqual(
            self.work_request.scheduler_tags_required, sorted(self.require_tags)
        )
        self.assertIsNone(self.work_request.dynamic_task_data)

    def assertNotConfigured(self) -> None:
        """The task is fully unconfigured."""
        self.assertIsNone(self.work_request.configured_task_data)
        self.assertEqual(self.work_request.scheduler_tags_provided, [])
        self.assertEqual(self.work_request.scheduler_tags_required, [])
        self.assertIsNone(self.work_request.dynamic_task_data)

    def test_lookup_task_configuration_collection_explicit_none(
        self,
    ) -> None:
        self.work_request.task_data["task_configuration"] = None
        task = self.work_request.get_task()
        self.assertIsNone(task.data.task_configuration)
        self.assertIsNone(task._lookup_task_configuration_collection())

    def test_lookup_task_configuration_collection_failed_default(self) -> None:
        del self.work_request.task_data["task_configuration"]
        task = self.work_request.get_task()
        self.assertEqual(
            task.data.task_configuration,
            task.data.DEFAULT_TASK_CONFIGURATION_LOOKUP,
        )
        self.enterContext(
            mock.patch.object(
                self.work_request, "lookup_single", side_effect=KeyError()
            )
        )
        self.assertIsNone(task._lookup_task_configuration_collection())

    def test_lookup_task_configuration_collection_failed_custom(self) -> None:
        self.work_request.task_data["task_configuration"] = "custom"
        task = self.work_request.get_task()
        self.assertEqual(task.data.task_configuration, "custom")
        self.enterContext(
            mock.patch.object(
                self.work_request,
                "lookup_single",
                side_effect=KeyError("expected error"),
            )
        )
        with self.assertRaisesRegex(KeyError, r"expected error"):
            task._lookup_task_configuration_collection()

    def test_lookup_task_configuration_collection_success(self) -> None:
        PLACEHOLDER = "COLLECTION_PLACEHOLDER"
        result = SimpleNamespace()
        result.collection = PLACEHOLDER
        self.enterContext(
            mock.patch.object(
                self.work_request,
                "lookup_single",
                return_value=result,
            )
        )
        task = self.work_request.get_task()
        self.assertEqual(
            task._lookup_task_configuration_collection(), PLACEHOLDER
        )

    def test_errors_unset_configured_values(self) -> None:
        self.work_request.configured_task_data = {
            **self.sample_task_data,
            "build_architecture": "arm64",
        }
        self.work_request.dynamic_task_data = {
            **self.sample_dynamic_data,
            "input_source_artifact_id": 1001,
        }
        self.work_request.scheduler_tags_provided = ["provided"]
        self.work_request.scheduler_tags_required = ["required"]

        task = self.get_task()
        self.prepare_for_configuration.side_effect = RuntimeError(
            "expected error"
        )
        with self.assertRaisesRegex(RuntimeError, "expected error"):
            task.apply_task_configuration()

        self.lookup_task_configuration_collection.assert_not_called()
        self.apply_configuration.assert_not_called()
        self.compute_scheduler_tags.assert_not_called()
        self.assertNotConfigured()

    def test_config_collection_lookup_raises(self) -> None:
        task = self.get_task()
        self.lookup_task_configuration_collection.side_effect = KeyError(
            "expected error"
        )

        with self.assertRaisesRegex(KeyError, "expected error"):
            task.apply_task_configuration()

        self.assertNotConfigured()

    def test_config_collection_lookup_none(self) -> None:
        task = self.get_task()
        self.lookup_task_configuration_collection.return_value = None

        task.apply_task_configuration()
        self.assertConfigured(task, with_task_config=False)

    def test_config_collection_lookup_succeeds(self) -> None:
        task = self.get_task()
        task.apply_task_configuration()
        self.assertConfigured(task)

    def test_apply_configuration_fails(self) -> None:
        task = self.get_task()
        self.apply_configuration.side_effect = TaskConfigError("expected error")
        with self.assertRaisesRegex(TaskConfigError, "expected error"):
            task.apply_task_configuration()

        self.assertEqual(
            self.work_request.configured_task_data,
            self.work_request.task_data,
        )
        self.assertIsNone(self.work_request.dynamic_task_data)
        self.assertEqual(self.work_request.scheduler_tags_provided, [])
        self.assertEqual(self.work_request.scheduler_tags_required, [])

    def test_apply_configuration_contributes_tags(self) -> None:
        del self.work_request.task_data["task_configuration"]
        self.work_request.save()
        task = self.work_request.get_task()
        self.apply_configuration.return_value = Changes(
            {}, {}, provide_tags={"p"}, require_tags={"r"}
        )
        tagset_add = self.enterContext(
            self.spy("debusine.server.tags.Tagset.add")
        )
        task.apply_task_configuration()

        self.assertEqual(
            self.work_request.configured_task_data,
            self.work_request.task_data,
        )
        self.assertIsNone(self.work_request.dynamic_task_data)

        # Tags have been contributed
        self.assertIn("p", self.work_request.scheduler_tags_provided)
        self.assertIn("r", self.work_request.scheduler_tags_required)

        # Tags have been contributed with the correct provenance
        p_found = False
        r_found = False
        for call in tagset_add.call_args_list:
            if call.args[2] == set("p"):
                p_found = True
                self.assertEqual(
                    call.args[1], ttags.ProvenanceProvided.WORKSPACE
                )
            elif call.args[2] == set("r"):
                r_found = True
                self.assertEqual(
                    call.args[1], wtags.ProvenanceRequired.WORKSPACE
                )
        self.assertTrue(p_found)
        self.assertTrue(r_found)

    def test_compute_scheduler_tags_fails(self) -> None:
        task = self.get_task()
        self.compute_scheduler_tags.side_effect = TaskConfigError(
            "expected error"
        )
        with self.assertRaisesRegex(TaskConfigError, "expected error"):
            task.apply_task_configuration()

        self.assertEqual(
            self.work_request.configured_task_data,
            self.work_request.task_data,
        )
        self.assertEqual(self.work_request.scheduler_tags_required, [])
        self.assertEqual(self.work_request.scheduler_tags_provided, [])
        self.assertIsNone(self.work_request.dynamic_task_data)

    def test_persist_input_fields(self) -> None:
        sid = self.playground.create_debian_environment(
            codename="sid", architecture="amd64"
        ).artifact
        assert sid is not None
        source = self.playground.create_minimal_source_package_artifact()
        work_request = self.playground.create_sbuild_work_request(
            source=source, environment=sid, architecture="amd64"
        )
        self.playground.advance_work_request(work_request, mark_running=True)
        assert work_request.dynamic_task_data is not None

        fields = work_request.dynamic_task_data["task_input_fields"]
        self.assertIn("input_source_artifact", fields)
        self.assertIn("input_extra_binary_artifacts", fields)
        self.assertIn("environment", fields)
        self.assertIn("extra_repositories", fields)
        self.assertIn("debusine_fqdn", fields)
        self.assertEqual(
            fields["input_source_artifact"]["artifact_id"], source.id
        )
        self.assertEqual(fields["environment"]["artifact_id"], sid.id)
