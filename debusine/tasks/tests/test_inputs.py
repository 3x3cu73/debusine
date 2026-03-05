# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for task input fields."""

import inspect
import re
from types import SimpleNamespace
from typing import Any, override
from unittest import mock

from debusine.artifacts.models import (
    ArtifactCategory,
    CollectionCategory,
    DebianBinaryPackage,
    DebianUpload,
)
from debusine.client.models import RelationType
from debusine.tasks import (
    BaseExternalTask,
    BaseTaskWithExecutor,
    ExtraRepositoryMixin,
    TaskConfigError,
)
from debusine.tasks.executors import ExecutorImageCategory
from debusine.tasks.inputs import (
    BuildArchitectureInput,
    DataFieldInput,
    DataListFieldInput,
    DebusineFQDNInput,
    EnvironmentInput,
    ExtraRepositoriesInput,
    ExtraRepositoriesSerializer,
    MultiInputList,
    MultiInputListSerializer,
    OptionalEnvironmentInput,
    OptionalPydanticSerializer,
    OptionalSingleInput,
    PydanticListSerializer,
    PydanticSerializer,
    ScalarSerializer,
    SingleInput,
    SingleInputList,
    SuiteArchiveInput,
    SuiteArchiveInputSerializer,
    TaskFieldContainer,
    TaskInput,
    UploadArtifactsInput,
)
from debusine.tasks.models import (
    BaseDynamicTaskData,
    BaseTaskInputArtifact,
    ExtraDebusineRepository,
    ExtraExternalRepository,
    InputArtifactMultiple,
    InputCollectionSingle,
    LookupMultiple,
)
from debusine.tasks.server import TaskDatabaseInterface
from debusine.tasks.tests.helper_mixin import MockTaskDatabase
from debusine.test import TestCase
from debusine.utils import extract_generic_type_arguments


class InputTests[TI: TaskInput[Any]](TestCase):
    """Test case that can work as a container for task input fields."""

    #: Field class to be tested, filled by __init_subclass__
    field_class: type[TI]
    #: Mock task type to use for self.task
    mock_task_class = BaseExternalTask[Any, Any]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Fill lookup_type from typing information."""
        super().__init_subclass__(**kwargs)
        [cls.field_class] = extract_generic_type_arguments(cls, InputTests)

    @override
    def setUp(self) -> None:
        super().setUp()
        # self.field is typed here, but set later by test methods
        self.field: TI
        # Task database for resolving fields
        self.task_database = MockTaskDatabase()
        self.lookup_single_artifact = self.enterContext(
            mock.patch.object(self.task_database, "lookup_single_artifact")
        )
        self.lookup_multiple_artifacts = self.enterContext(
            mock.patch.object(self.task_database, "lookup_multiple_artifacts")
        )
        self.lookup_single_collection = self.enterContext(
            mock.patch.object(self.task_database, "lookup_single_collection")
        )
        self.lookup_singleton_collection = self.enterContext(
            mock.patch.object(self.task_database, "lookup_singleton_collection")
        )
        self.lookup_environment = self.enterContext(
            mock.patch.object(self.task_database, "lookup_environment")
        )
        self.get_server_setting = self.enterContext(
            mock.patch.object(self.task_database, "get_server_setting")
        )
        self.get_fallback_architecture = self.enterContext(
            mock.patch.object(self.task_database, "get_fallback_architecture")
        )
        self.export_suite_signing_keys = self.enterContext(
            mock.patch.object(self.task_database, "export_suite_signing_keys")
        )
        self.find_related_artifacts = self.enterContext(
            mock.patch.object(self.task_database, "find_related_artifacts")
        )
        # Mock task to use for tests
        self.task = mock.MagicMock(spec=self.mock_task_class)
        self.task.name = "TASKNAME"
        self.task.data = SimpleNamespace()
        # Mock check_category
        self.check_category = self.enterContext(
            mock.patch("debusine.tasks.inputs.ArtifactInput.check_category")
        )

    def set_task_data_field_value(self, value: Any) -> None:
        """Mock self.field.get_field to return the given value."""
        self.get_field = self.enterContext(
            mock.patch.object(self.field, "get_field", return_value=value)
        )

    def resolve(self) -> Any:
        """Call self.field.resolve and return its result."""
        return self.field.resolve(self.task, self.task_database)

    def make_multi(
        self,
        *artifacts: BaseTaskInputArtifact,
        label: str | None = None,
        lookup: LookupMultiple | None = None,
    ) -> InputArtifactMultiple:
        """Create an InputArtifactMultiple instance."""
        assert hasattr(self.field, "field")
        return InputArtifactMultiple(
            label=label or self.field.field,
            lookup=lookup or self.get_field.return_value,
            artifacts=list(artifacts),
        )

    def test_has_serializer(self) -> None:
        if not hasattr(self, "field_class") or inspect.isabstract(
            self.field_class
        ):
            return
        if not hasattr(self.field_class, "serializer"):
            self.fail(
                f"{self.field_class} has no serializer defined"
            )  # pragma: no cover


class SerializerTestCase(TestCase):
    """Base test case for serializer tests."""

    def make_multi(
        self,
        *artifacts: BaseTaskInputArtifact,
        label: str = "label",
        lookup: LookupMultiple = LookupMultiple(("lookup",)),
    ) -> InputArtifactMultiple:
        """Create an InputArtifactMultiple instance."""
        return InputArtifactMultiple(
            label=label, lookup=lookup, artifacts=list(artifacts)
        )


class ConcreteTaskInput(TaskInput[str]):
    """Concrete task input."""

    serializer = ScalarSerializer(str)

    def __init__(self, value: str) -> None:
        """Resolve input field to a string constant."""
        self.value = value

    @override
    def resolve(
        self,
        task: BaseExternalTask[Any, Any],
        task_database: TaskDatabaseInterface,
    ) -> str:
        raise NotImplementedError()


class TaskInputTest(InputTests[ConcreteTaskInput]):
    """Tests for :py:class:`TaskInput`."""

    def test_registered_in_inputs(self) -> None:
        class A(TaskFieldContainer):
            field = ConcreteTaskInput("test")

        self.assertIn("field", A.inputs)

    def test_input_name(self) -> None:
        class A(TaskFieldContainer):
            field = ConcreteTaskInput("test")

        self.assertEqual(A.inputs["field"].name, "field")

    def test_inputs_subclassing(self) -> None:
        class A(TaskFieldContainer):
            field1 = ConcreteTaskInput("one")

        class B(A):
            field2 = ConcreteTaskInput("two")

        self.assertIn("field1", A.inputs)
        self.assertNotIn("field2", A.inputs)
        self.assertIn("field1", B.inputs)
        self.assertIn("field2", B.inputs)

    def test_inputs_subclassing_multiple_inheritance(self) -> None:
        class A(TaskFieldContainer):
            field1 = ConcreteTaskInput("one")

        class B(A):
            field2 = ConcreteTaskInput("two")

        class C(A):
            field3 = ConcreteTaskInput("three")

        class D(C, B):
            field4 = ConcreteTaskInput("four")

        self.assertEqual(list(A.inputs), ["field1"])
        self.assertEqual(list(B.inputs), ["field1", "field2"])
        self.assertEqual(list(C.inputs), ["field1", "field3"])
        self.assertEqual(
            list(D.inputs), ["field1", "field2", "field3", "field4"]
        )

    def test_not_resolved(self) -> None:
        class A(TaskFieldContainer):
            field = ConcreteTaskInput("test")

        a = A()
        with self.assertRaisesRegex(
            TaskConfigError, r"Cannot access unresolved input 'field'"
        ):
            a.field


class TaskFieldContainerTests(TestCase):
    """Tests for :py:class:`TaskFieldContainer`."""

    def setUp(self) -> None:
        super().setUp()

        class Container(TaskFieldContainer):
            field = ConcreteTaskInput("test")

        self.container = Container()

    def test_field_is_resolved(self) -> None:
        self.assertFalse(self.container.field_is_resolved("field"))
        self.container.field = "foo"
        self.assertTrue(self.container.field_is_resolved("field"))

    def test_save_field_values(self) -> None:
        self.container.field = "field value"

        dynamic_data = BaseDynamicTaskData()
        self.assertNotIn("task_input_fields", dynamic_data.model_fields_set)

        self.container.save_field_values(dynamic_data)

        self.assertEqual(dynamic_data.task_input_fields["field"], "field value")
        self.assertIn("task_input_fields", dynamic_data.model_fields_set)

    def test_save_field_values_preserve_existing(self) -> None:
        self.container.field = "field value"

        dynamic_data = BaseDynamicTaskData()
        dynamic_data.task_input_fields["other"] = "other value"

        self.container.save_field_values(dynamic_data)

        self.assertEqual(
            dynamic_data.task_input_fields,
            {
                "field": "field value",
                "other": "other value",
            },
        )

    def test_restore_field_values(self) -> None:
        dynamic_data = BaseDynamicTaskData()
        dynamic_data.task_input_fields["field"] = "field value"
        self.assertFalse(self.container.field_is_resolved("field"))
        self.container.restore_field_values(dynamic_data)
        self.assertTrue(self.container.field_is_resolved("field"))
        self.assertEqual(self.container.field, "field value")

    def test_restore_field_values_ignores_undefined_fields(self) -> None:
        dynamic_data = BaseDynamicTaskData()
        dynamic_data.task_input_fields["field"] = "field value"
        dynamic_data.task_input_fields["other"] = "other value"
        self.container.restore_field_values(dynamic_data)
        self.assertTrue(self.container.field_is_resolved("field"))
        self.assertEqual(self.container.field, "field value")
        self.assertNotIn("other", self.container.__dict__)


class ConcreteDataFieldInput(DataFieldInput[int, None]):
    """Concrete version of DataFieldInput."""

    serializer = ScalarSerializer(type(None))

    @override
    def resolve(
        self,
        task: BaseExternalTask[Any, Any],
        task_database: TaskDatabaseInterface,
    ) -> None:
        raise NotImplementedError()


class DataFieldInputTest(InputTests[ConcreteDataFieldInput]):
    """Tests for :py:class:`DataFieldInput`."""

    def setUp(self) -> None:
        super().setUp()

        class Fields(TaskFieldContainer):
            field_default = self.field_class()
            field_test = self.field_class(field="test")
            field_test_nested = self.field_class(field="test.nested")

        self.fields = Fields()

    def test_field_default(self) -> None:
        self.assertEqual(
            self.fields.inputs["field_default"].field,  # type: ignore[attr-defined]
            "field_default",
        )

    def test_get_field(self) -> None:
        data = SimpleNamespace()
        data.value = 1
        data.unset = None
        data.nested = SimpleNamespace()
        data.nested.value = 2

        for field, expected in (
            ("value", 1),
            ("nested.value", 2),
            ("unset", None),
        ):
            with self.subTest(field=field):
                f = ConcreteDataFieldInput(field=field)
                self.assertEqual(f.get_field(data), expected)

    def test_get_field_fails(self) -> None:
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
                f.get_field(data)

    def test_get_field_invalid_type(self) -> None:
        data = SimpleNamespace()

        value: Any
        for value in ("foo", [], {}):
            with self.subTest(value=repr(value)):
                data.value = value
                f = ConcreteDataFieldInput(field="value")
                with self.assertRaisesRegex(
                    TaskConfigError,
                    re.escape(
                        f"Task data field 'value' is {value!r}"
                        f" which is not of type <class 'int'>"
                    ),
                ):
                    f.get_field(data)


class ConcreteDataListFieldInput(DataListFieldInput[int, None]):
    """Concrete version of DataListFieldInput."""

    serializer = ScalarSerializer(type(None))

    @override
    def resolve(
        self,
        task: BaseExternalTask[Any, Any],
        task_database: TaskDatabaseInterface,
    ) -> None:
        raise NotImplementedError()


class DataListFieldInputTest(InputTests[ConcreteDataListFieldInput]):
    """Tests for :py:class:`DataListFieldInput`."""

    def setUp(self) -> None:
        super().setUp()

        class Fields(TaskFieldContainer):
            field_default = self.field_class()
            field_test = self.field_class(field="test")
            field_test_nested = self.field_class(field="test.nested")

        self.fields = Fields()

    def test_field_default(self) -> None:
        self.assertEqual(
            self.fields.inputs["field_default"].field,  # type: ignore[attr-defined]
            "field_default",
        )

    def test_get_field(self) -> None:
        data = SimpleNamespace()
        data.empty = []
        data.value = [1]
        data.unset = None
        data.nested = SimpleNamespace()
        data.nested.value = [2]

        for field, expected in (
            ("empty", []),
            ("value", [1]),
            ("nested.value", [2]),
            ("unset", []),
        ):
            with self.subTest(field=field):
                f = self.field_class(field=field)
                self.assertEqual(f.get_field(data), expected)

    def test_get_field_fails(self) -> None:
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
                f = self.field_class(field=field)
                f.get_field(data)

    def test_get_field_invalid_type(self) -> None:
        data = SimpleNamespace()

        value: Any
        for value in (1, 3.14, object()):
            with self.subTest(value=repr(value)):
                data.value = value
                f = self.field_class(field="value")
                with self.assertRaisesRegex(
                    TaskConfigError,
                    re.escape(
                        f"Task data field 'value' is {value!r} which is not"
                        " of type <class 'collections.abc.Collection'>"
                    ),
                ):
                    f.get_field(data)

    def test_get_field_invalid_item_type(self) -> None:
        data = SimpleNamespace()

        value: Any
        for value in ([None], ["foo"], [[], 1]):
            with self.subTest(value=repr(value)):
                data.value = value
                f = self.field_class(field="value")
                with self.assertRaisesRegex(
                    TaskConfigError,
                    re.escape(
                        f"Task data field value[0] is {value[0]!r}"
                        f" which is not of type <class 'int'>"
                    ),
                ):
                    f.get_field(data)


class SingleInputTests(InputTests[SingleInput]):
    """Tests for :py:class:`SingleInput`."""

    def setUp(self) -> None:
        super().setUp()
        self.field = self.field_class()
        self.field.field = "field"

    def test_none(self) -> None:
        self.set_task_data_field_value(None)
        with self.assertRaises(AssertionError):
            self.field.resolve(self.task, self.task_database)
        self.lookup_single_artifact.assert_not_called()
        self.check_category.assert_not_called()

    def test_has_value(self) -> None:
        self.set_task_data_field_value(1)
        self.lookup_single_artifact.return_value = "RESULT"
        self.assertEqual(self.resolve(), "RESULT")
        self.lookup_single_artifact.assert_called_once_with(1, label="field")
        self.check_category.assert_called_with("RESULT")


class OptionalSingleInputTests(InputTests[OptionalSingleInput]):
    """Tests for :py:class:`OptioanlSingleInput`."""

    def setUp(self) -> None:
        super().setUp()
        self.field = self.field_class()
        self.field.field = "field"

    def test_none(self) -> None:
        self.set_task_data_field_value(None)
        self.assertEqual(self.resolve(), None)
        self.lookup_single_artifact.assert_not_called()
        self.check_category.assert_not_called()

    def test_has_value(self) -> None:
        self.set_task_data_field_value("LOOKUP")
        self.lookup_single_artifact.return_value = "RESULT"
        self.assertEqual(self.resolve(), "RESULT")
        self.lookup_single_artifact.assert_called_once_with(
            "LOOKUP", label="field"
        )
        self.check_category.assert_called_with("RESULT")


class SingleInputListTests(InputTests[SingleInputList]):
    """Tests for :py:class:`SingleInputList`."""

    def setUp(self) -> None:
        super().setUp()
        self.field = self.field_class()
        self.field.field = "field"

    def test_empty_list(self) -> None:
        self.set_task_data_field_value([])
        self.assertEqual(self.resolve(), [])
        self.lookup_single_artifact.assert_not_called()
        self.check_category.assert_not_called()

    def test_multiple_results(self) -> None:
        self.set_task_data_field_value([1, "two"])
        self.lookup_single_artifact.side_effect = ["foo", "bar"]
        self.assertEqual(self.resolve(), ["foo", "bar"])
        self.lookup_single_artifact.assert_has_calls(
            [mock.call(1, label="field"), mock.call("two", label="field")]
        )
        self.check_category.assert_has_calls(
            [mock.call("foo"), mock.call("bar")]
        )


class MultiInputListTests(InputTests[MultiInputList]):
    """Tests for :py:class:`MultiInputList`."""

    binary = BaseTaskInputArtifact(
        artifact_id=1,
        category=ArtifactCategory.BINARY_PACKAGE,
        data=DebianBinaryPackage(
            srcpkg_name="unsigned",
            srcpkg_version="1.0",
            deb_fields={
                "Package": "hello",
                "Version": "1.0-1",
                "Architecture": "amd64",
            },
            deb_control_files=[],
        ),
    )

    def test_empty_categories(self) -> None:
        self.field = self.field_class()
        self.field.field = "field"

        lookups = [LookupMultiple((1,))]
        self.set_task_data_field_value(lookups)

        results = [
            InputArtifactMultiple(
                lookup=self.get_field.return_value[0],
                label="field",
                artifacts=[self.binary],
            )
        ]
        self.lookup_multiple_artifacts.return_value = results[0]

        self.assertEqual(self.resolve(), results)

        self.lookup_multiple_artifacts.assert_called_with(
            lookups[0], label="field"
        )
        self.check_category.assert_not_called()

    def test_with_categories(self) -> None:
        self.field = MultiInputList(
            field="test", categories=[ArtifactCategory.BINARY_PACKAGE]
        )

        lookups = [
            LookupMultiple((1,)),
            LookupMultiple((2,)),
        ]
        self.set_task_data_field_value(lookups)

        results = [
            InputArtifactMultiple(
                lookup=self.get_field.return_value[0],
                label="field",
                artifacts=[self.binary],
            ),
            InputArtifactMultiple(
                lookup=self.get_field.return_value[1],
                label="field",
                artifacts=[self.binary, self.binary],
            ),
        ]
        self.lookup_multiple_artifacts.side_effect = results
        self.assertEqual(self.resolve(), results)
        self.check_category.assert_has_calls(
            [
                mock.call(results[0].artifacts[0], "test[0][0]"),
                mock.call(results[1].artifacts[0], "test[1][0]"),
                mock.call(results[1].artifacts[1], "test[1][1]"),
            ]
        )


class UploadArtifactsInputTests(InputTests[UploadArtifactsInput]):
    """Tests for :py:class:`UploadArtifactsInput`."""

    binary = BaseTaskInputArtifact(
        artifact_id=1,
        category=ArtifactCategory.BINARY_PACKAGE,
        data=DebianBinaryPackage(
            srcpkg_name="unsigned",
            srcpkg_version="1.0",
            deb_fields={
                "Package": "hello",
                "Version": "1.0-1",
                "Architecture": "amd64",
            },
            deb_control_files=[],
        ),
    )
    binary1 = BaseTaskInputArtifact(
        artifact_id=1,
        category=ArtifactCategory.BINARY_PACKAGE,
        data=DebianBinaryPackage(
            srcpkg_name="unsigned",
            srcpkg_version="1.0",
            deb_fields={
                "Package": "hello",
                "Version": "1.0-1",
                "Architecture": "amd64",
            },
            deb_control_files=[],
        ),
    )
    binary2 = BaseTaskInputArtifact(
        artifact_id=2,
        category=ArtifactCategory.BINARY_PACKAGE,
        data=DebianBinaryPackage(
            srcpkg_name="unsigned-doc",
            srcpkg_version="1.0",
            deb_fields={
                "Package": "unsigned",
                "Version": "1.0-1",
                "Architecture": "all",
            },
            deb_control_files=[],
        ),
    )
    upload = BaseTaskInputArtifact(
        artifact_id=3,
        category=ArtifactCategory.UPLOAD,
        data=DebianUpload(
            type="dpkg",
            changes_fields={
                "Architecture": "all",
                "Files": [{"name": "unsigned-doc_1.0_all.deb"}],
            },
        ),
    )

    def setUp(self) -> None:
        super().setUp()
        self.field = self.field_class()
        self.field.field = "field"

    def test_empty(self) -> None:
        self.set_task_data_field_value([])
        self.assertEqual(self.resolve(), self.make_multi())
        self.find_related_artifacts.assert_not_called()

    def test_no_uploads(self) -> None:
        self.set_task_data_field_value(["LOOKUP"])
        self.lookup_multiple_artifacts.return_value = self.make_multi(
            self.binary
        )
        self.assertEqual(self.resolve(), self.make_multi(self.binary))
        self.lookup_multiple_artifacts.assert_called_once_with(
            ["LOOKUP"], label="field"
        )
        self.find_related_artifacts.assert_not_called()

    def test_expand_uploads(self) -> None:
        self.set_task_data_field_value(["LOOKUP"])
        self.lookup_multiple_artifacts.return_value = self.make_multi(
            self.binary1, self.upload
        )
        self.find_related_artifacts.return_value = self.make_multi(self.binary2)
        result = self.resolve()
        self.assertEqual(
            [x.artifact_id for x in result.artifacts],
            [x.artifact_id for x in (self.binary1, self.binary2)],
        )
        self.find_related_artifacts.assert_called_once_with(
            [self.upload.artifact_id],
            target_category=ArtifactCategory.BINARY_PACKAGE,
            relation_type=RelationType.EXTENDS,
            label="field",
        )


class EnvironmentInputTests(InputTests[EnvironmentInput]):
    """Tests for :py:class:`EnvironmentInput`."""

    mock_task_class = BaseTaskWithExecutor

    @override
    def setUp(self) -> None:
        super().setUp()
        self.task.build_architecture = "BUILDARCH"
        self.task.backend = "BACKEND"

    def test_defaults(self) -> None:
        self.field = EnvironmentInput(field="field")
        self.set_task_data_field_value("LOOKUP")
        self.lookup_environment.return_value = "foo"
        self.assertEqual(self.resolve(), "foo")
        self.check_category.assert_called_once_with("foo")
        self.lookup_environment.assert_called_once_with(
            "LOOKUP",
            architecture="BUILDARCH",
            backend="BACKEND",
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=None,
            try_variant="TASKNAME",
            label="field",
        )

    def test_set_backend_false(self) -> None:
        self.field = EnvironmentInput(set_backend=False, field="field")
        self.set_task_data_field_value("LOOKUP")
        self.lookup_environment.return_value = "foo"
        self.assertEqual(self.resolve(), "foo")
        self.check_category.assert_called_once_with("foo")
        self.lookup_environment.assert_called_once_with(
            "LOOKUP",
            architecture="BUILDARCH",
            backend=None,
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=None,
            try_variant="TASKNAME",
            label="field",
        )

    def test_try_variant_failse(self) -> None:
        self.field = EnvironmentInput(try_variant=False, field="field")
        self.set_task_data_field_value("LOOKUP")
        self.lookup_environment.return_value = "foo"
        self.assertEqual(self.resolve(), "foo")
        self.check_category.assert_called_once_with("foo")
        self.lookup_environment.assert_called_once_with(
            "LOOKUP",
            architecture="BUILDARCH",
            backend="BACKEND",
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=None,
            try_variant=None,
            label="field",
        )

    def test_image_category(self) -> None:
        self.field = EnvironmentInput(
            image_category=ExecutorImageCategory.TARBALL, field="field"
        )
        self.set_task_data_field_value("LOOKUP")
        self.lookup_environment.return_value = "foo"
        self.assertEqual(self.resolve(), "foo")
        self.check_category.assert_called_once_with("foo")
        self.lookup_environment.assert_called_once_with(
            "LOOKUP",
            architecture="BUILDARCH",
            backend="BACKEND",
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=ExecutorImageCategory.TARBALL,
            try_variant="TASKNAME",
            label="field",
        )

    def test_field_is_required(self) -> None:
        self.field = EnvironmentInput(field="test")
        self.set_task_data_field_value(None)
        with self.assertRaises(AssertionError):
            self.resolve()


class OptionalEnvironmentInputTests(InputTests[OptionalEnvironmentInput]):
    """Tests for :py:class:`OptionalEnvironmentInput`."""

    mock_task_class = BaseTaskWithExecutor

    @override
    def setUp(self) -> None:
        super().setUp()
        self.task.build_architecture = "BUILDARCH"
        self.task.backend = "BACKEND"

    def test_defaults(self) -> None:
        self.field = OptionalEnvironmentInput(field="field")
        self.set_task_data_field_value("LOOKUP")
        self.lookup_environment.return_value = "foo"
        self.assertEqual(self.resolve(), "foo")
        self.check_category.assert_called_once_with("foo")
        self.lookup_environment.assert_called_once_with(
            "LOOKUP",
            architecture="BUILDARCH",
            backend="BACKEND",
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=None,
            try_variant="TASKNAME",
            label="field",
        )

    def test_missing(self) -> None:
        self.field = OptionalEnvironmentInput(field="field")
        self.set_task_data_field_value(None)
        self.assertIsNone(self.resolve())
        self.check_category.assert_not_called()
        self.lookup_environment.assert_not_called()


class SuiteArchiveInputTests(InputTests[SuiteArchiveInput]):
    """Tests for :py:class:`SuiteArchiveInput`."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self.suite = InputCollectionSingle(
            collection_id=1,
            scope_name="scope",
            workspace_name="workspace",
            category=CollectionCategory.SUITE,
            name="sid",
            data={},
            lookup="TODO",
            label="test",
        )
        self.archive = InputCollectionSingle(
            collection_id=2,
            scope_name="scope",
            workspace_name="workspace",
            category=CollectionCategory.ARCHIVE,
            name="_",
            data={},
            lookup="TODO",
            label="test",
        )
        self.field = self.field_class(field="test")
        self.set_task_data_field_value("LOOKUP")
        self.lookup_single_collection.return_value = self.suite
        self.lookup_singleton_collection.return_value = None

    def test_suite_only(self) -> None:
        self.assertEqual(self.resolve(), (self.suite, None))
        self.lookup_single_collection.assert_called_once_with(
            "LOOKUP", label="test"
        )
        self.lookup_singleton_collection.assert_called_once_with(
            CollectionCategory.ARCHIVE, label="test"
        )

    def test_suite_archive(self) -> None:
        self.lookup_singleton_collection.return_value = self.archive
        self.assertEqual(self.resolve(), (self.suite, self.archive))

    def test_wrong_suite_category(self) -> None:
        self.lookup_single_collection.return_value = self.suite.model_copy(
            update={"category": CollectionCategory.TEST}
        )
        with self.assertRaisesRegex(
            TaskConfigError,
            rf"^test: unexpected collection category: "
            rf"'{CollectionCategory.TEST}'\. "
            rf"Expected: '{CollectionCategory.SUITE}'$",
        ):
            self.resolve()


class ExtraRepositoriesInputTests(InputTests[ExtraRepositoriesInput]):
    """Tests for :py:class:`ExtraRepositoriesInput`."""

    mock_task_class = ExtraRepositoryMixin

    def setUp(self) -> None:
        super().setUp()
        self.suite_trixie_local = InputCollectionSingle(
            collection_id=1,
            scope_name="scope",
            workspace_name="workspace",
            category=CollectionCategory.SUITE,
            name="trixie-local",
            data={"components": ["main"]},
            lookup="TODO",
            label="test",
        )
        self.signing_key = "\n".join(
            (
                "-----BEGIN PGP PUBLIC KEY BLOCK-----",
                "",
                "ABCDEFGHI",
                "-----END PGP PUBLIC KEY BLOCK-----",
            )
        )
        self.field = ExtraRepositoriesInput(field="test")
        self.get_server_setting.return_value = "deb.example.com"

    def test_none(self) -> None:
        self.set_task_data_field_value(None)
        self.assertEqual(self.resolve(), None)

    def test_empty_list(self) -> None:
        self.set_task_data_field_value([])
        self.assertEqual(self.resolve(), [])

    def test_external(self) -> None:
        repo = ExtraExternalRepository(
            url="https://example.org", suite="sid", components=["main"]
        )
        self.set_task_data_field_value([repo])
        self.assertEqual(self.resolve(), [repo])

        self.lookup_single_collection.assert_not_called()
        self.get_server_setting.assert_not_called()
        self.export_suite_signing_keys.assert_not_called()

    def test_debusine(self) -> None:
        self.lookup_single_collection.return_value = self.suite_trixie_local
        self.export_suite_signing_keys.return_value = self.signing_key
        self.set_task_data_field_value(
            [
                ExtraDebusineRepository(
                    suite="trixie-local@debian:suite", components=["main"]
                )
            ]
        )
        resolved = self.resolve()
        self.assertEqual(
            resolved,
            [
                ExtraExternalRepository(
                    url="http://deb.example.com/scope/workspace",
                    suite="trixie-local",
                    components=["main"],
                    signing_key=self.signing_key,
                )
            ],
        )

        self.lookup_single_collection.assert_called_with(
            "trixie-local@debian:suite", label="test"
        )
        self.get_server_setting.assert_called_once_with(
            "DEBUSINE_DEBIAN_ARCHIVE_PRIMARY_FQDN"
        )
        self.export_suite_signing_keys.assert_called_once_with(
            self.suite_trixie_local.collection_id
        )

    def test_missing_components(self) -> None:
        self.lookup_single_collection.return_value = (
            self.suite_trixie_local.model_copy(update={"data": {}})
        )
        self.export_suite_signing_keys.return_value = self.signing_key
        self.set_task_data_field_value(
            [
                ExtraDebusineRepository(
                    suite="trixie-local@debian:suite", components=None
                )
            ]
        )
        with self.assertRaisesRegex(
            TaskConfigError,
            "'components' not set for trixie-local@debian:suite",
        ):
            self.resolve()

        self.lookup_single_collection.assert_called_with(
            "trixie-local@debian:suite", label="test"
        )
        self.get_server_setting.assert_called_once_with(
            "DEBUSINE_DEBIAN_ARCHIVE_PRIMARY_FQDN"
        )
        self.export_suite_signing_keys.assert_not_called()

    def test_default_components(self) -> None:
        self.lookup_single_collection.return_value = (
            self.suite_trixie_local.model_copy(
                update={"data": {"components": ["main", "contrib", "non-free"]}}
            )
        )
        self.export_suite_signing_keys.return_value = self.signing_key
        self.set_task_data_field_value(
            [
                ExtraDebusineRepository(
                    suite="trixie-local@debian:suite", components=None
                )
            ]
        )

        resolved = self.resolve()
        self.assertEqual(
            resolved,
            [
                ExtraExternalRepository(
                    url="http://deb.example.com/scope/workspace",
                    suite="trixie-local",
                    components=["main", "contrib", "non-free"],
                    signing_key=self.signing_key,
                )
            ],
        )
        self.lookup_single_collection.assert_called_with(
            "trixie-local@debian:suite", label="test"
        )
        self.get_server_setting.assert_called_once_with(
            "DEBUSINE_DEBIAN_ARCHIVE_PRIMARY_FQDN"
        )
        self.export_suite_signing_keys.assert_called_once_with(
            self.suite_trixie_local.collection_id
        )

    def test_explicit_components(self) -> None:
        self.lookup_single_collection.return_value = (
            self.suite_trixie_local.model_copy(
                update={"data": {"components": ["main", "contrib", "non-free"]}}
            )
        )
        self.export_suite_signing_keys.return_value = self.signing_key
        self.set_task_data_field_value(
            [
                ExtraDebusineRepository(
                    suite="trixie-local@debian:suite",
                    components=["main", "contrib"],
                )
            ]
        )
        resolved = self.resolve()

        self.assertEqual(
            resolved,
            [
                ExtraExternalRepository(
                    url="http://deb.example.com/scope/workspace",
                    suite="trixie-local",
                    components=["main", "contrib"],
                    signing_key=self.signing_key,
                )
            ],
        )
        self.lookup_single_collection.assert_called_with(
            "trixie-local@debian:suite", label="test"
        )
        self.get_server_setting.assert_called_once_with(
            "DEBUSINE_DEBIAN_ARCHIVE_PRIMARY_FQDN"
        )
        self.export_suite_signing_keys.assert_called_once_with(
            self.suite_trixie_local.collection_id
        )


class DebusineFQDNInputTests(InputTests[DebusineFQDNInput]):
    """Tests for :py:class:`DebusineFQDNInput`."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self.field = self.field_class()
        self.get_server_setting = self.enterContext(
            mock.patch.object(self.task_database, "get_server_setting")
        )

    def test_resolve(self) -> None:
        self.get_server_setting.return_value = "FQDN"
        self.assertEqual(self.resolve(), "FQDN")
        self.get_server_setting.assert_called_once_with("DEBUSINE_FQDN")


class BuildArchitectureInputTests(InputTests[BuildArchitectureInput]):
    """Tests for :py:class:`BuildArchitectureInput`."""

    def setUp(self) -> None:
        super().setUp()
        self.field = self.field_class()

    def test_with_value(self) -> None:
        self.set_task_data_field_value("arm64")
        self.assertEqual(self.resolve(), "arm64")
        self.get_fallback_architecture.assert_not_called()

    def test_with_fallback(self) -> None:
        self.set_task_data_field_value(None)
        self.get_fallback_architecture.return_value = (
            mock.sentinel.build_architecture
        )
        self.assertEqual(self.resolve(), mock.sentinel.build_architecture)
        self.get_fallback_architecture.assert_called_once_with()


class ScalarSerializerTests(SerializerTestCase):
    """Tests for :py:class:`ScalarSerializer`."""

    def test_serialization(self) -> None:
        serializer = ScalarSerializer(int)
        self.assertEqual(serializer.serialize(3), 3)
        self.assertEqual(serializer.deserialize(3), 3)

    def test_invalid_value(self) -> None:
        serializer = ScalarSerializer(int)
        with self.assertRaisesRegex(
            ValueError, r"Value 'foo' is not an instance of <class 'int'>"
        ):
            serializer.deserialize("foo")


class PydanticSerializerTests(SerializerTestCase):
    """Tests for :py:class:`PydanticSerializer`."""

    sample = DebianBinaryPackage(
        srcpkg_name="unsigned",
        srcpkg_version="1.0",
        deb_fields={
            "Package": "hello",
            "Version": "1.0-1",
            "Architecture": "amd64",
        },
        deb_control_files=[],
    )

    def test_serialization(self) -> None:
        serializer = PydanticSerializer(DebianBinaryPackage)
        serialized = serializer.serialize(self.sample)
        assert isinstance(serialized, dict)
        deserialized = serializer.deserialize(serialized)
        self.assertEqual(deserialized, self.sample)


class OptionalPydanticSerializerTests(SerializerTestCase):
    """Tests for :py:class:`OptionalPydanticSerializer`."""

    sample = DebianBinaryPackage(
        srcpkg_name="unsigned",
        srcpkg_version="1.0",
        deb_fields={
            "Package": "hello",
            "Version": "1.0-1",
            "Architecture": "amd64",
        },
        deb_control_files=[],
    )

    def test_serialization(self) -> None:
        serializer = OptionalPydanticSerializer(DebianBinaryPackage)
        serialized = serializer.serialize(self.sample)
        assert isinstance(serialized, dict)
        deserialized = serializer.deserialize(serialized)
        self.assertEqual(deserialized, self.sample)

    def test_serialize_none(self) -> None:
        serializer = OptionalPydanticSerializer(DebianBinaryPackage)
        serialized = serializer.serialize(None)
        self.assertIsNone(serialized)
        deserialized = serializer.deserialize(None)
        self.assertIsNone(deserialized)


class PydanticListSerializerTests(SerializerTestCase):
    """Tests for :py:class:`PydanticSerializer`."""

    sample = DebianBinaryPackage(
        srcpkg_name="unsigned",
        srcpkg_version="1.0",
        deb_fields={
            "Package": "hello",
            "Version": "1.0-1",
            "Architecture": "amd64",
        },
        deb_control_files=[],
    )

    def test_serialization(self) -> None:
        serializer = PydanticListSerializer(DebianBinaryPackage)
        serialized = serializer.serialize([self.sample])
        assert isinstance(serialized, list)
        for idx, item in enumerate(serialized):
            with self.subTest(idx=idx):
                assert isinstance(item, dict)
        deserialized = serializer.deserialize(serialized)
        self.assertEqual(deserialized, [self.sample])

    def test_deserialize_invalid_type(self) -> None:
        serializer = PydanticListSerializer(DebianBinaryPackage)
        with self.assertRaisesRegex(
            ValueError, r"Value 'foo' is not an instance of <class 'list'>"
        ):
            serializer.deserialize("foo")


class MultiInputListSerializerTests(SerializerTestCase):
    """Tests for :py:class:`MultiInputListSerializer`."""

    sample = BaseTaskInputArtifact(
        artifact_id=1,
        category=ArtifactCategory.BINARY_PACKAGE,
        data=DebianBinaryPackage(
            srcpkg_name="unsigned",
            srcpkg_version="1.0",
            deb_fields={
                "Package": "hello",
                "Version": "1.0-1",
                "Architecture": "amd64",
            },
            deb_control_files=[],
        ),
    )

    def test_serialization_list(self) -> None:
        sample = [
            self.make_multi(self.sample, self.sample),
            self.make_multi(self.sample),
        ]
        serializer = MultiInputListSerializer()
        serialized = serializer.serialize(sample)
        assert isinstance(serialized, list)
        assert isinstance(serialized[0], dict)
        deserialized = serializer.deserialize(serialized)
        self.assertEqual(deserialized, sample)

    def test_deserialize_invalid_type(self) -> None:
        serializer = MultiInputListSerializer()
        with self.assertRaisesRegex(
            ValueError, r"Value 'foo' is not an instance of <class 'list'>"
        ):
            serializer.deserialize("foo")

    def test_deserialize_invalid_list_item_type(self) -> None:
        serializer = MultiInputListSerializer()
        with self.assertRaisesRegex(
            ValueError,
            "Input should be a valid dictionary"
            " or instance of InputArtifactMultiple",
        ):
            serializer.deserialize(["foo"])


class SuiteArchiveInputSerializerTests(SerializerTestCase):
    """Tests for :py:class:`SuiteArchiveInputSerializer`."""

    suite = InputCollectionSingle(
        label="field",
        lookup="lookup",
        collection_id=1,
        scope_name="scope",
        workspace_name="workspace",
        category=CollectionCategory.SUITE,
        name="sid",
        data={},
    )
    archive = InputCollectionSingle(
        label="field",
        lookup="lookup",
        collection_id=2,
        scope_name="scope",
        workspace_name="workspace",
        category=CollectionCategory.ARCHIVE,
        name="_",
        data={},
    )

    def test_serialization_both_set(self) -> None:
        sample = (self.suite, self.archive)
        serializer = SuiteArchiveInputSerializer()
        serialized = serializer.serialize(sample)
        assert isinstance(serialized, list)
        deserialized = serializer.deserialize(serialized)
        self.assertEqual(deserialized, sample)

    def test_serialization_archive_unset(self) -> None:
        sample = (self.suite, None)
        serializer = SuiteArchiveInputSerializer()
        serialized = serializer.serialize(sample)
        assert isinstance(serialized, list)
        deserialized = serializer.deserialize(serialized)
        self.assertEqual(deserialized, sample)

    def test_deserialize_invalid_type(self) -> None:
        serializer = SuiteArchiveInputSerializer()
        with self.assertRaisesRegex(
            ValueError, r"Value 'foo' is not an instance of <class 'list'>"
        ):
            serializer.deserialize("foo")

    def test_deserialize_invalid_length(self) -> None:
        serializer = SuiteArchiveInputSerializer()
        with self.assertRaisesRegex(
            ValueError, r"Value \[\] should be a list of exactly two items"
        ):
            serializer.deserialize([])


class ExtraRepositoriesSerializerTests(SerializerTestCase):
    """Tests for :py:class:`ExtraRepositoriesSerializer`."""

    sample = ExtraExternalRepository(
        url="https://example.org", suite="sid", components=["main"]
    )

    def test_serialization_list(self) -> None:
        serializer = ExtraRepositoriesSerializer()
        serialized = serializer.serialize([self.sample, self.sample])
        assert isinstance(serialized, list)
        deserialized = serializer.deserialize(serialized)
        self.assertEqual(deserialized, [self.sample, self.sample])

    def test_serialization_none(self) -> None:
        serializer = ExtraRepositoriesSerializer()
        serialized = serializer.serialize(None)
        self.assertIsNone(serialized)
        deserialized = serializer.deserialize(None)
        self.assertIsNone(deserialized)
