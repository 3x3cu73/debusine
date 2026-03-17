# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the DBTask input fields."""

from typing import ClassVar
from unittest import mock

from debusine.db.models import WorkRequest
from debusine.db.playground import scenarios
from debusine.db.tasks.inputs import TaskConfigurationCollection
from debusine.db.tasks.resolver import DBFieldResolver
from debusine.tasks.models import BaseTaskData, LookupSingle
from debusine.test.django import TestCase


class TaskConfigurationCollectionTests(TestCase):
    """Tests for :py:class:`TaskConfigurationCollection`."""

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

    def get_resolver(
        self, lookup: LookupSingle | None = None
    ) -> DBFieldResolver:
        super().setUp()
        task = self.work_request.get_task()
        resolver = DBFieldResolver(task)
        self.enterContext(
            mock.patch.object(resolver, "get_field", return_value=lookup)
        )
        return resolver

    def test_model_default(self) -> None:
        data = BaseTaskData()
        self.assertEqual(
            data.task_configuration,
            BaseTaskData.DEFAULT_TASK_CONFIGURATION_LOOKUP,
        )

    def test_model_explicit_none(self) -> None:
        data = BaseTaskData(task_configuration=None)
        self.assertIsNone(data.task_configuration)

    def test_lookup_none(
        self,
    ) -> None:
        resolver = self.get_resolver(None)
        field = TaskConfigurationCollection(field="field")
        result = field.resolve(resolver)
        self.assertIsNone(result)

    def test_failed_default(self) -> None:
        resolver = self.get_resolver(
            BaseTaskData.DEFAULT_TASK_CONFIGURATION_LOOKUP
        )
        self.enterContext(
            mock.patch.object(
                self.work_request, "lookup_single", side_effect=KeyError()
            )
        )
        field = TaskConfigurationCollection(field="field")
        self.assertIsNone(field.resolve(resolver))

    def test_failed_custom(self) -> None:
        resolver = self.get_resolver("custom")
        self.enterContext(
            mock.patch.object(
                self.work_request,
                "lookup_single",
                side_effect=KeyError("expected error"),
            )
        )
        field = TaskConfigurationCollection(field="field")
        with self.assertRaisesRegex(KeyError, r"expected error"):
            field.resolve(resolver)

    def test_success(self) -> None:
        resolver = self.get_resolver(
            BaseTaskData.DEFAULT_TASK_CONFIGURATION_LOOKUP
        )
        field = TaskConfigurationCollection(field="field")
        value = field.resolve(resolver)
        assert value is not None
        self.assertEqual(
            value.collection,
            self.scenario.default_task_configuration_collection,
        )
