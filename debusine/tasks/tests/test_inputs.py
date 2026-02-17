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

from debusine.tasks import BaseTask, TaskConfigError
from debusine.tasks.inputs import DataFieldInput, MultiInputList, TaskInput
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
