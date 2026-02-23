# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for task input fields."""

import re
from types import SimpleNamespace
from typing import Any, cast, override
from unittest import mock

from debusine.artifacts.models import CollectionCategory
from debusine.tasks import BaseTask, BaseTaskWithExecutor, TaskConfigError
from debusine.tasks.executors import ExecutorImageCategory
from debusine.tasks.inputs import (
    DataFieldInput,
    EnvironmentInput,
    MultiInputList,
    OptionalEnvironmentInput,
    TaskInput,
)
from debusine.tasks.models import LookupMultiple
from debusine.tasks.server import TaskDatabaseInterface
from debusine.tasks.tests.helper_mixin import FakeTaskDatabase
from debusine.test import TestCase


class ConcreteTaskInput(TaskInput[str]):
    """Concrete task input."""

    def __init__(self, value: str) -> None:
        """Resolve input field to a string constant."""
        self.value = value

    @override
    def resolve(
        self, task: BaseTask[Any, Any], task_database: TaskDatabaseInterface
    ) -> str:
        return self.value


class InputTests(TestCase):
    """Test case that can work as a container for task input fields."""

    inputs: dict[str, TaskInput[Any]] = {}

    def setUp(self) -> None:
        super().setUp()
        # Restore the fields to unresolved state
        for name in self.inputs:
            self.__dict__.pop(name, None)


class TaskInputTest(InputTests):
    """Tests for :py:class:`TaskInput`."""

    field = ConcreteTaskInput("test")

    def test_input_name(self) -> None:
        self.assertEqual(self.inputs["field"].name, "field")

    def test_registered_in_inputs(self) -> None:
        self.assertIn("field", self.inputs)

    def test_inputs_subclassing(self) -> None:
        class A:
            inputs: dict[str, TaskInput[Any]] = {}
            field1 = ConcreteTaskInput("one")

        class B(A):
            field2 = ConcreteTaskInput("two")

        self.assertIn("field1", A.inputs)
        self.assertNotIn("field2", A.inputs)
        self.assertIn("field1", B.inputs)
        self.assertIn("field2", B.inputs)

    def test_not_resolved(self) -> None:
        with self.assertRaisesRegex(
            TaskConfigError, r"Cannot access unresolved input 'field'"
        ):
            self.field  # type: ignore[arg-type]

    def test_resolve(self) -> None:
        TaskInput.resolve_inputs(
            cast(BaseTask[Any, Any], self), cast(TaskDatabaseInterface, None)
        )
        self.assertEqual(self.field, "test")  # type: ignore[arg-type]


class ConcreteDataFieldInput(DataFieldInput[str]):
    """Concrete version of DataFieldInput."""

    @override
    def resolve(
        self, task: BaseTask[Any, Any], task_database: TaskDatabaseInterface
    ) -> str:
        raise NotImplementedError()


class DataFieldInputTest(InputTests):
    """Tests for :py:class:`DataFieldInput`."""

    inputs: dict[str, TaskInput[Any]] = {}
    field_default = ConcreteDataFieldInput()
    field_test = ConcreteDataFieldInput(field="test")
    field_test_nested = ConcreteDataFieldInput(field="test.nested")

    def test_field_default(self) -> None:
        self.assertEqual(
            self.inputs["field_default"].field,  # type: ignore[attr-defined]
            "field_default",
        )

    def test_resolve_field(self) -> None:
        data = SimpleNamespace()
        data.value = 1
        data.nested = SimpleNamespace()
        data.nested.value = 2

        for field, expected in (("value", 1), ("nested.value", 2)):
            with self.subTest(field=field):
                f = ConcreteDataFieldInput(field=field)
                self.assertEqual(f._resolve_field(data), expected)

    def test_resolve_field_fails(self) -> None:
        data = SimpleNamespace()
        data.nested = SimpleNamespace()

        for field in ("value", "nested.value"):
            with (
                self.subTest(Field=field),
                self.assertRaisesRegex(
                    TaskConfigError,
                    re.escape(f"Invalid input field: {field!r}"),
                ),
            ):
                f = ConcreteDataFieldInput(field=field)
                f._resolve_field(data)

    def test_get_lookup_single(self) -> None:
        field = ConcreteDataFieldInput(field="test")
        for value in None, 1, "foo":
            with (
                self.subTest(value=value),
                mock.patch.object(
                    field,
                    "_resolve_field",
                    return_value=value,
                ),
            ):
                self.assertEqual(field._get_lookup_single(mock.Mock()), value)

    def test_get_lookup_single_wrong_type(self) -> None:
        field = ConcreteDataFieldInput(field="test")
        value: Any
        for value in 3.14, [], {}:
            with (
                self.subTest(value=value),
                mock.patch.object(
                    field,
                    "_resolve_field",
                    return_value=value,
                ),
                self.assertRaises(AssertionError),
            ):
                field._get_lookup_single(mock.Mock())

    def test_get_lookup_multiple(self) -> None:
        field = ConcreteDataFieldInput(field="test")
        for value in (
            LookupMultiple((1,)),
            LookupMultiple((1, 2, "three")),
        ):
            with (
                self.subTest(value=repr(value)),
                mock.patch.object(
                    field,
                    "_resolve_field",
                    return_value=value,
                ),
            ):
                self.assertEqual(field._get_lookup_multiple(mock.Mock()), value)

    def test_get_lookup_multiple_wrong_type(self) -> None:
        field = ConcreteDataFieldInput(field="test")
        value: Any
        for value in None, 1, "foo", 3.14, [], {}:
            with (
                self.subTest(value=value),
                mock.patch.object(
                    field,
                    "_resolve_field",
                    return_value=value,
                ),
                self.assertRaises(AssertionError),
            ):
                field._get_lookup_multiple(mock.Mock())

    def test_get_lookup_list_None(self) -> None:
        field = ConcreteDataFieldInput(field="test")
        with mock.patch.object(
            field,
            "_resolve_field",
            return_value=None,
        ):
            self.assertEqual(field._get_lookup_list(mock.Mock()), [])

    def test_get_lookup_list(self) -> None:
        field = ConcreteDataFieldInput(field="test")
        for value in [], [1], [LookupMultiple((1,))]:
            with (
                self.subTest(value=repr(value)),
                mock.patch.object(
                    field,
                    "_resolve_field",
                    return_value=value,
                ),
            ):
                self.assertEqual(field._get_lookup_list(mock.Mock()), value)

    def test_get_lookup_list_wrong_type(self) -> None:
        field = ConcreteDataFieldInput(field="test")
        value: Any
        for value in 1, "foo", 3.14, {}:
            with (
                self.subTest(value=value),
                mock.patch.object(
                    field,
                    "_resolve_field",
                    return_value=value,
                ),
                self.assertRaises(AssertionError),
            ):
                field._get_lookup_list(mock.Mock())


class MultiInputListTests(InputTests):
    """Tests for :py:class:`MultiInputList`."""

    def test_empty_categories(self) -> None:
        task_database = FakeTaskDatabase()
        field = MultiInputList()
        task = SimpleNamespace()
        task.data = {}
        with (
            mock.patch.object(
                field, "_get_lookup_list", return_value=[LookupMultiple((1,))]
            ),
            mock.patch.object(
                task_database, "lookup_multiple_artifacts", return_value="foo"
            ),
            mock.patch.object(field, "check_category") as check_category,
        ):
            self.assertEqual(
                field.resolve(cast(BaseTask[Any, Any], task), task_database),
                ["foo"],
            )

        check_category.assert_not_called()


class EnvironmentInputTests(InputTests):
    """Tests for :py:class:`EnvironmentInput`."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self.task_database = FakeTaskDatabase()
        self.task = mock.MagicMock(spec=BaseTaskWithExecutor)
        self.task.name = "TASKNAME"
        self.task.build_architecture = mock.Mock(return_value="BUILDARCH")
        self.task.backend = "BACKEND"
        self.task.data = SimpleNamespace()

    def assertResolves(self, field: EnvironmentInput) -> None:
        with mock.patch.object(field, "_resolve_field", return_value="LOOKUP"):
            self.assertEqual(
                field.resolve(
                    cast(BaseTask[Any, Any], self.task), self.task_database
                ),
                "foo",
            )

    def test_defaults(self) -> None:
        field = EnvironmentInput()
        with (
            mock.patch.object(
                self.task_database, "get_environment", return_value="foo"
            ) as get_environment,
            mock.patch.object(field, "check_category") as check_category,
        ):
            self.assertResolves(field)

        check_category.assert_called()
        get_environment.assert_called_once_with(
            "LOOKUP",
            architecture="BUILDARCH",
            backend="BACKEND",
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=None,
            try_variant="TASKNAME",
        )

    def test_set_backend_false(self) -> None:
        field = EnvironmentInput(set_backend=False)
        with (
            mock.patch.object(
                self.task_database, "get_environment", return_value="foo"
            ) as get_environment,
            mock.patch.object(field, "check_category") as check_category,
        ):
            self.assertResolves(field)

        check_category.assert_called()
        get_environment.assert_called_once_with(
            "LOOKUP",
            architecture="BUILDARCH",
            backend=None,
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=None,
            try_variant="TASKNAME",
        )

    def test_try_variant_failse(self) -> None:
        field = EnvironmentInput(try_variant=False)
        with (
            mock.patch.object(
                self.task_database, "get_environment", return_value="foo"
            ) as get_environment,
            mock.patch.object(field, "check_category") as check_category,
        ):
            self.assertResolves(field)

        check_category.assert_called()
        get_environment.assert_called_once_with(
            "LOOKUP",
            architecture="BUILDARCH",
            backend="BACKEND",
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=None,
            try_variant=None,
        )

    def test_image_category(self) -> None:
        field = EnvironmentInput(image_category=ExecutorImageCategory.TARBALL)
        with (
            mock.patch.object(
                self.task_database, "get_environment", return_value="foo"
            ) as get_environment,
            mock.patch.object(field, "check_category") as check_category,
        ):
            self.assertResolves(field)

        check_category.assert_called()
        get_environment.assert_called_once_with(
            "LOOKUP",
            architecture="BUILDARCH",
            backend="BACKEND",
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=ExecutorImageCategory.TARBALL,
            try_variant="TASKNAME",
        )

    def test_field_is_required(self) -> None:
        field = EnvironmentInput(field="test")
        self.task.data.test = None
        with self.assertRaises(AssertionError):
            (
                field.resolve(
                    cast(BaseTask[Any, Any], self.task), self.task_database
                ),
            )


class OptionalEnvironmentInputTests(InputTests):
    """Tests for :py:class:`OptionalEnvironmentInput`."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self.task_database = FakeTaskDatabase()
        self.task = mock.MagicMock(spec=BaseTaskWithExecutor)
        self.task.name = "TASKNAME"
        self.task.build_architecture = mock.Mock(return_value="BUILDARCH")
        self.task.backend = "BACKEND"
        self.task.data = {}

    def test_defaults(self) -> None:
        field = OptionalEnvironmentInput()
        with (
            mock.patch.object(field, "_resolve_field", return_value="LOOKUP"),
            mock.patch.object(
                self.task_database, "get_environment", return_value="foo"
            ) as get_environment,
            mock.patch.object(field, "check_category") as check_category,
        ):
            self.assertEqual(
                field.resolve(
                    cast(BaseTask[Any, Any], self.task), self.task_database
                ),
                "foo",
            )

        check_category.assert_called()
        get_environment.assert_called_once_with(
            "LOOKUP",
            architecture="BUILDARCH",
            backend="BACKEND",
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=None,
            try_variant="TASKNAME",
        )

    def test_missing(self) -> None:
        field = OptionalEnvironmentInput()
        with (
            mock.patch.object(field, "_resolve_field", return_value=None),
            mock.patch.object(
                self.task_database, "get_environment", return_value="foo"
            ) as get_environment,
            mock.patch.object(field, "check_category") as check_category,
        ):
            self.assertIsNone(
                field.resolve(
                    cast(BaseTask[Any, Any], self.task), self.task_database
                )
            )

        check_category.assert_not_called()
        get_environment.assert_not_called()
