# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Input artifacts for tasks."""

import abc
import enum
from collections.abc import Collection as ABCCollection
from operator import attrgetter
from types import GenericAlias
from typing import (
    Any,
    ClassVar,
    NotRequired,
    TYPE_CHECKING,
    TypedDict,
    Unpack,
    assert_never,
    override,
)

import pydantic

from debusine.artifacts.models import ArtifactCategory, CollectionCategory
from debusine.client.models import RelationType
from debusine.tasks.executors import ExecutorImageCategory
from debusine.tasks.models import (
    ArtifactInfo,
    BaseDynamicTaskData,
    BaseTaskInputArtifact,
    ExtraDebusineRepository,
    ExtraExternalRepository,
    ExtraRepository,
    InputArtifactMultiple,
    InputCollectionSingle,
    LookupMultiple,
    LookupSingle,
)
from debusine.tasks.server import TaskDatabaseInterface
from debusine.utils import extract_generic_type_arguments

if TYPE_CHECKING:
    from debusine.tasks import BaseExternalTask


class Stage(enum.IntEnum):
    """Sorted enumeration for stages in preparing tasks for scheduling."""

    #: Inputs needed to prepare tasks for configuration lookup
    PENDING = 1
    #: Inputs needed to prepare tasks for running
    RUNNING = 2


class TaskFieldContainer:
    """Class that can contain task fields."""

    #: Inputs defined in this task class
    inputs: dict[str, "TaskInput[Any]"] = {}

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Merge input field definitions from multiple parents."""
        super().__init_subclass__()
        inputs: dict[str, "TaskInput[Any]"] = {}
        for parent in reversed(cls.__mro__):
            if not issubclass(parent, TaskFieldContainer):
                continue
            inputs.update(parent.inputs)
        inputs.update(cls.inputs)
        cls.inputs = inputs

    def field_is_resolved(self, name: str) -> bool:
        """Return True if the field has been resolved."""
        return name in self.__dict__

    def save_field_values(self, dynamic_data: BaseDynamicTaskData) -> None:
        """
        Save field values in a BaseDynamicTaskData.

        Fields not defined in this container that are already saved are
        preserved: this allows multiple field containers to serialize to the
        same BaseDynamicTaskData, as long as their names do not conflict.
        """
        task_input_fields = dynamic_data.task_input_fields
        for name, field in self.inputs.items():
            task_input_fields[name] = field.serialize_value(getattr(self, name))

        # We need to perform an assignment to task_input_fields and not just
        # modify it in place, otherwise the pydantic model will consider the
        # field unset and not serialize it
        dynamic_data.task_input_fields = task_input_fields

    def restore_field_values(self, dynamic_data: BaseDynamicTaskData) -> None:
        """
        Restore field values serialized in a BaseDynamicTaskData.

        Stored fields with names not defined in this container are ignored:
        this allows multiple field containers to serialize to the same
        BaseDynamicTaskData, as long as their names do not conflict.
        """
        for name, value in dynamic_data.task_input_fields.items():
            if (field := self.inputs.get(name)) is None:
                continue
            setattr(self, name, field.deserialize_value(value))


class TaskInputKwargs(TypedDict):
    """Argument typing for TaskInput constructor."""

    stage: NotRequired[Stage]


class TaskInputSerializer[ValueType](abc.ABC):
    """Serialize/deserialize a TaskInfo value."""

    @abc.abstractmethod
    def serialize(self, value: ValueType) -> Any:
        """Serialize a value to a structure for JSON."""

    @abc.abstractmethod
    def deserialize(self, value: Any) -> ValueType:
        """Deserialize a value from a structure from JSON."""


class ScalarSerializer[ValueType](TaskInputSerializer[ValueType]):
    """Serialize/deserialize a scalar value that already fits in JSON."""

    def __init__(self, value_type: type[ValueType]) -> None:
        """Store the type used to validate serialized values."""
        self.value_type = value_type

    @override
    def serialize(self, value: ValueType) -> Any:
        return value

    @override
    def deserialize(self, value: Any) -> ValueType:
        if not isinstance(value, self.value_type):
            raise ValueError(
                f"Value {value!r} is not an instance of {self.value_type}"
            )
        return value


class PydanticSerializer[ValueType: pydantic.BaseModel](
    TaskInputSerializer[ValueType]
):
    """Serialize/deserialize a pydantic model."""

    def __init__(self, value_type: type[ValueType]) -> None:
        """Store the Pydantic model used to validate serialized values."""
        self.value_type = value_type

    @override
    def serialize(self, value: ValueType) -> Any:
        return value.model_dump(mode="json")

    @override
    def deserialize(self, value: Any) -> ValueType:
        return self.value_type.model_validate(value)


class OptionalPydanticSerializer[ValueType: pydantic.BaseModel](
    TaskInputSerializer[ValueType | None]
):
    """Serialize/deserialize a pydantic model."""

    def __init__(self, value_type: type[ValueType]) -> None:
        """Store the Pydantic model used to validate serialized values."""
        self.value_type = value_type

    @override
    def serialize(self, value: ValueType | None) -> Any:
        if value is None:
            return None
        return value.model_dump(mode="json")

    @override
    def deserialize(self, value: Any) -> ValueType | None:
        if value is None:
            return None
        return self.value_type.model_validate(value)


class PydanticListSerializer[ItemType: pydantic.BaseModel](
    TaskInputSerializer[list[ItemType]]
):
    """Serialize/deserialize a list of pydantic models."""

    def __init__(self, item_type: type[ItemType]) -> None:
        """Store the Pydantic model used to validate serialized values."""
        self.item_type = item_type

    @override
    def serialize(self, value: list[ItemType]) -> Any:
        return [item.model_dump(mode="json") for item in value]

    @override
    def deserialize(self, value: Any) -> list[ItemType]:
        if not isinstance(value, list):
            raise ValueError(f"Value {value!r} is not an instance of {list}")
        return [self.item_type.model_validate(item) for item in value]


class TaskInput[ValueType](abc.ABC):
    """Representation for one or more input artifacts for a task."""

    name: str
    stage: Stage
    serializer: ClassVar[TaskInputSerializer[ValueType]]

    @abc.abstractmethod
    def resolve(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> ValueType:
        """Resolve the input from task data."""

    def __init__(self, stage: Stage = Stage.RUNNING) -> None:
        """
        Declare an input field.

        :param stage: stage of task preparation when the field is needed
        """
        self.stage = stage

    def __set_name__(self, owner: type[TaskFieldContainer], name: str) -> None:
        """Set the field name at class construction."""
        self.name = name
        # Avoid sharing the inputs definition across all subclasses of
        # BaseExternalTask
        if "inputs" not in owner.__dict__:
            owner.inputs = owner.inputs.copy()
        owner.inputs[name] = self

    def __get__(
        self,
        obj: TaskFieldContainer,
        _: type[TaskFieldContainer] | None = None,
    ) -> ValueType:
        """Look up this input in the task object."""
        from debusine.tasks import TaskConfigError

        # If __get__ is called, it means that self.name is not in obj.__dict__,
        # which only happens if resolve_to_task has not yet been called
        raise TaskConfigError(f"Cannot access unresolved input {self.name!r}")

    def resolve_to_task(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> None:
        """Resolve this input and set the result in the task dict."""
        task.__dict__[self.name] = self.resolve(task, task_database)

    def serialize_value(self, value: ValueType) -> Any:
        """Serialize a value for storing in dynamic task data."""
        return self.serializer.serialize(value)

    def deserialize_value(self, value: Any) -> ValueType:
        """Serialize a value for storing in dynamic task data."""
        return self.serializer.deserialize(value)


class DataFieldInputKwargs(TaskInputKwargs):
    """Argument typing for DataFieldInput constructor."""

    field: NotRequired[str]


class DataFieldInput[LookupType, ValueType](TaskInput[ValueType]):
    """Input field that resolves values based on a task data field."""

    field: str
    # Actual lookup type, filled by __init_subclass__
    lookup_type: type[LookupType]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Fill lookup_type from typing information."""
        super().__init_subclass__(**kwargs)
        [cls.lookup_type, _] = extract_generic_type_arguments(
            cls, DataFieldInput
        )
        # Given that we use lookup_type for isinstance checks, if it is a
        # generic alias we can strip the parameterization and only keep the
        # original type. This allows to type LookupType as ABCCollection[foo]
        # and have isinstance checks against ABCCollection
        if isinstance(cls.lookup_type, GenericAlias):
            cls.lookup_type = cls.lookup_type.__origin__

    def __init__(
        self, field: str | None = None, **kwargs: Unpack[TaskInputKwargs]
    ) -> None:
        """
        Declare an input defined by a task data field.

        :param field: dot-separated list of lookup names in task data. Defaults
          to the input member name
        """
        super().__init__(**kwargs)
        if field is not None:
            self._set_field_name(field)

    def __set_name__(self, owner: type[TaskFieldContainer], name: str) -> None:
        """Set the field name at class construction."""
        super().__set_name__(owner, name)
        if not hasattr(self, "field"):
            self._set_field_name(name)

    def _set_field_name(self, name: str) -> None:
        """Set the attribute name used to look up the value in task input."""
        self.field = name
        self.getter = attrgetter(name)

    def get_field(self, task_data: Any) -> LookupType | None:
        """Look up the value corresponding to self.field in task_data."""
        # Prevent import loop
        from debusine.tasks import TaskConfigError

        try:
            lookup: Any = self.getter(task_data)
        except AttributeError:
            raise TaskConfigError(f"Invalid input field: {self.field!r}")
        if lookup is None:
            return None
        if not isinstance(lookup, self.lookup_type):
            raise TaskConfigError(
                f"Task data field {self.field!r} is {lookup!r}"
                f" which is not of type {self.lookup_type}"
            )
        return lookup


class DataListFieldInput[LookupType, ValueType](
    DataFieldInput[ABCCollection[LookupType], ValueType]
):
    """DataFieldInput that resolves to a list of type checked elements."""

    # Type of each list item, filled by __init_subclass__
    item_type: type[LookupType]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Fill lookup_type from typing information."""
        super().__init_subclass__(**kwargs)
        [cls.item_type, _] = extract_generic_type_arguments(
            cls, DataListFieldInput
        )

    @override
    def get_field(self, task_data: Any) -> ABCCollection[LookupType]:
        # Prevent import loop
        from debusine.tasks import TaskConfigError

        lookups = super().get_field(task_data)
        if lookups is None:
            return []
        for idx, lookup in enumerate(lookups):
            if not isinstance(lookup, self.item_type):
                raise TaskConfigError(
                    f"Task data field {self.field}[{idx}] is {lookup!r}"
                    f" which is not of type {self.item_type}"
                )
        return lookups


class ArtifactInputKwargs(DataFieldInputKwargs):
    """Argument typing for ArtifactInput constructor."""

    categories: NotRequired[ABCCollection[ArtifactCategory]]


class ArtifactInput[LookupType, ValueType](
    DataFieldInput[LookupType, ValueType]
):
    """Look up artifacts enforcing their types."""

    categories: tuple[ArtifactCategory, ...] | None

    def __init__(
        self,
        *,
        categories: ABCCollection[ArtifactCategory] | None = None,
        **kwargs: Unpack[DataFieldInputKwargs],
    ) -> None:
        """
        Look up artifacts enforcing their type.

        :param field: dot-separated list of lookup names in task data
        :param categories: list of acceptable artifact categories
        """
        super().__init__(**kwargs)
        self.categories = tuple(categories) if categories is not None else None

    def check_category(
        self, info: BaseTaskInputArtifact, field_name: str | None = None
    ) -> None:
        """Check the category of an ArtifactInfo."""
        # Prevent import loop
        from debusine.tasks import ensure_artifact_categories

        if self.categories is None:
            return

        # TODO: this should not happen, as we are checking the results of
        # database lookups which always have a category. However, info.category
        # can be None for compatibility during a transition time of merging
        # with InputArtifactMultiple, which needs to be able to deserialize
        # from only a list of artifact IDs
        assert info.category is not None

        ensure_artifact_categories(
            configuration_key=field_name or self.field,
            category=info.category,
            expected=self.categories,
        )


class ArtifactListInput[LookupType, ValueType](
    ArtifactInput[ABCCollection[LookupType], ValueType],
    DataListFieldInput[LookupType, ValueType],
):
    """Input taking a list of artifact lookups, enforcing their types."""


class SingleInput(ArtifactInput[LookupSingle, ArtifactInfo]):
    """One single input artifact specified in a task data field."""

    serializer = PydanticSerializer(ArtifactInfo)

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> ArtifactInfo:
        lookup = self.get_field(task.data)
        assert lookup is not None
        info = task_database.lookup_single_artifact(lookup, label=self.field)
        self.check_category(info)
        return info


class OptionalSingleInput(ArtifactInput[LookupSingle, ArtifactInfo | None]):
    """One optional single input artifact specified in a task data field."""

    serializer = OptionalPydanticSerializer(ArtifactInfo)

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> ArtifactInfo | None:
        lookup = self.get_field(task.data)
        if lookup is None:
            return None
        info = task_database.lookup_single_artifact(lookup, label=self.field)
        self.check_category(info)
        return info


class SingleInputList(ArtifactListInput[LookupSingle, list[ArtifactInfo]]):
    """A list of single input artifact lookups in a task data field."""

    serializer = PydanticListSerializer(ArtifactInfo)

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> list[ArtifactInfo]:
        infos: list[ArtifactInfo] = []
        for lookup in self.get_field(task.data):
            assert isinstance(lookup, LookupSingle)
            info = task_database.lookup_single_artifact(
                lookup, label=self.field
            )
            self.check_category(info)
            infos.append(info)
        return infos


class MultiInput(ArtifactInput[LookupMultiple, InputArtifactMultiple]):
    """A list of multiple artifacts lookups specified in a task data field."""

    serializer = PydanticSerializer(InputArtifactMultiple)

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> InputArtifactMultiple:
        lookup = self.get_field(task.data)
        assert lookup is not None
        result = task_database.lookup_multiple_artifacts(
            lookup, label=self.field
        )
        if self.categories is not None:
            for i, artifact in enumerate(result.artifacts):
                self.check_category(artifact, f"{self.field}[{i}]")
        return result


class MultiInputListSerializer(
    TaskInputSerializer[list[InputArtifactMultiple]]
):
    """Serialize/deserialize a list of InputArtifactMultiple."""

    @override
    def serialize(self, value: list[InputArtifactMultiple]) -> Any:
        return [item.model_dump(mode="json") for item in value]

    @override
    def deserialize(self, value: Any) -> list[InputArtifactMultiple]:
        if not isinstance(value, list):
            raise ValueError(f"Value {value!r} is not an instance of {list}")

        res: list[InputArtifactMultiple] = [
            InputArtifactMultiple.model_validate(item) for item in value
        ]
        return res


class MultiInputList(
    ArtifactListInput[LookupMultiple, list[InputArtifactMultiple]]
):
    """A multiple artifacts lookup specified in a task data field."""

    serializer = MultiInputListSerializer()

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> list[InputArtifactMultiple]:
        infos: list[InputArtifactMultiple] = []
        for lookup_idx, lookup in enumerate(self.get_field(task.data)):
            result = task_database.lookup_multiple_artifacts(
                lookup, label=self.field
            )
            if self.categories is not None:
                for result_idx, artifact in enumerate(result.artifacts):
                    self.check_category(
                        artifact, f"{self.field}[{lookup_idx}][{result_idx}]"
                    )
            infos.append(result)
        return infos


class UploadArtifactsInput(
    ArtifactInput[LookupMultiple, InputArtifactMultiple]
):
    """A multiple artifact lookup finding all related binaries in an upload."""

    serializer = PydanticSerializer(InputArtifactMultiple)

    @override
    def __init__(self, **kwargs: Unpack[ArtifactInputKwargs]) -> None:
        categories_with_upload = [ArtifactCategory.UPLOAD]
        categories_with_upload.extend(kwargs.get("categories") or ())
        kwargs["categories"] = categories_with_upload
        super().__init__(**kwargs)

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> InputArtifactMultiple:
        lookup = self.get_field(task.data)
        assert lookup is not None

        # Incrementally build the result set
        result: list[BaseTaskInputArtifact] = []

        # Lookup the initial set of packages
        upload_ids: list[int] = []
        initial = task_database.lookup_multiple_artifacts(
            lookup, label=self.field
        ).artifacts
        for i, artifact in enumerate(initial):
            if artifact.category == ArtifactCategory.UPLOAD:
                # File uploads for later expansion
                assert artifact.artifact_id is not None
                upload_ids.append(artifact.artifact_id)
            else:
                self.check_category(artifact, f"{self.field}[{i}]")
                result.append(artifact)

        # Expand with binaries related to uploads
        if upload_ids:
            result.extend(
                task_database.find_related_artifacts(
                    upload_ids,
                    target_category=ArtifactCategory.BINARY_PACKAGE,
                    relation_type=RelationType.EXTENDS,
                    label=self.field,
                ).artifacts
            )

        return InputArtifactMultiple(
            lookup=lookup, label=self.field, artifacts=result
        )


class EnvironmentInputKwargs(ArtifactInputKwargs):
    """Argument typing for EnvironmentInput constructor."""

    image_category: NotRequired[ExecutorImageCategory | None]
    set_backend: NotRequired[bool]
    try_variant: NotRequired[bool]


class EnvironmentInput(ArtifactInput[LookupSingle, ArtifactInfo]):
    """One environment artifact specified in a task data field."""

    serializer = PydanticSerializer(ArtifactInfo)

    def __init__(
        self,
        *,
        image_category: ExecutorImageCategory | None = None,
        set_backend: bool = True,
        try_variant: bool = True,
        **kwargs: Unpack[ArtifactInputKwargs],
    ) -> None:
        """
        Look up artifacts enforcing their type.

        :param field: dot-separated list of lookup names in task data
        :param categories: list of acceptable artifact categories
        :param image_category: try to use an environment with this image
          category; defaults to the image category needed by the executor
          for `self.backend`
        :param set_backend: if True (default), try to use an environment
          matching `self.backend`
        :param try_variant: if True (default), try to use an environment
          whose variant is `self.name`, but fall back to looking up an
          environment without a variant if the first lookup fails
        """
        super().__init__(**kwargs)
        self.image_category = image_category
        self.set_backend = set_backend
        self.try_variant = try_variant

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any,Any]",
        task_database: TaskDatabaseInterface,
    ) -> ArtifactInfo:
        # Prevent import loop
        from debusine.tasks import BaseTaskWithExecutor

        assert isinstance(task, BaseTaskWithExecutor)
        lookup = self.get_field(task.data)
        assert lookup is not None
        info = task_database.lookup_environment(
            lookup,
            architecture=task.build_architecture,
            backend=task.backend if self.set_backend else None,
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=self.image_category,
            try_variant=task.name if self.try_variant else None,
            label=self.field,
        )
        self.check_category(info)
        return info


class OptionalEnvironmentInput(
    ArtifactInput[LookupSingle, ArtifactInfo | None]
):
    """One optional environment artifact specified in a task data field."""

    serializer = OptionalPydanticSerializer(ArtifactInfo)

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any,Any]",
        task_database: TaskDatabaseInterface,
    ) -> ArtifactInfo | None:
        # Prevent import loop
        from debusine.tasks import BaseTaskWithExecutor

        assert isinstance(task, BaseTaskWithExecutor)
        lookup = self.get_field(task.data)
        if lookup is None:
            return None
        info = task_database.lookup_environment(
            lookup,
            architecture=task.build_architecture,
            backend=task.backend,
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=None,
            try_variant=task.name,
            label=self.field,
        )
        self.check_category(info)
        return info


class SuiteArchiveInputSerializer(
    TaskInputSerializer[
        tuple[InputCollectionSingle, InputCollectionSingle | None]
    ]
):
    """Serialize a suite, archive tuple."""

    @override
    def serialize(
        self, value: tuple[InputCollectionSingle, InputCollectionSingle | None]
    ) -> Any:
        return [
            value[0].model_dump(mode="json"),
            (
                value[1].model_dump(mode="json")
                if value[1] is not None
                else None
            ),
        ]

    @override
    def deserialize(
        self, value: Any
    ) -> tuple[InputCollectionSingle, InputCollectionSingle | None]:
        if not isinstance(value, list):
            raise ValueError(f"Value {value!r} is not an instance of {list}")
        if not len(value) == 2:
            raise ValueError(
                f"Value {value!r} should be a list of exactly two items"
            )
        return (
            InputCollectionSingle.model_validate(value[0]),
            (
                InputCollectionSingle.model_validate(value[1])
                if value[1] is not None
                else None
            ),
        )


class SuiteArchiveInput(
    DataFieldInput[
        LookupSingle, tuple[InputCollectionSingle, InputCollectionSingle | None]
    ]
):
    """Look up a suite and an archive based on a task data field."""

    serializer = SuiteArchiveInputSerializer()

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> tuple[InputCollectionSingle, InputCollectionSingle | None]:
        # Prevent import loop
        from debusine.tasks import ensure_collection_category

        lookup = self.get_field(task.data)
        assert lookup is not None

        suite = task_database.lookup_single_collection(lookup, label=self.field)
        ensure_collection_category(
            configuration_key=self.field,
            category=suite.category,
            expected=CollectionCategory.SUITE,
        )

        archive = task_database.lookup_singleton_collection(
            CollectionCategory.ARCHIVE, label=self.field
        )
        return suite, archive


class ExtraRepositoriesSerializer(
    TaskInputSerializer[list[ExtraExternalRepository] | None]
):
    """Serialize a list of extra repositories."""

    @override
    def serialize(
        self, value: list[ExtraExternalRepository] | None
    ) -> list[dict[str, Any]] | None:
        if value is None:
            return None
        return [item.model_dump(mode="json") for item in value]

    @override
    def deserialize(self, value: Any) -> list[ExtraExternalRepository] | None:
        if value is None:
            return None
        return [ExtraExternalRepository.model_validate(item) for item in value]


class ExtraRepositoriesInput(
    DataFieldInput[list[ExtraRepository], list[ExtraExternalRepository] | None]
):
    """Look up extra repositories."""

    serializer = ExtraRepositoriesSerializer()

    def _resolve_extra_repository(
        self,
        task_database: TaskDatabaseInterface,
        extra_repository: ExtraRepository,
    ) -> ExtraExternalRepository:
        """Resolve a single extra repository into the external form."""
        # Prevent import loop
        from debusine.tasks import TaskConfigError

        match extra_repository:
            case ExtraDebusineRepository():
                debusine_fqdn = task_database.get_server_setting(
                    "DEBUSINE_DEBIAN_ARCHIVE_PRIMARY_FQDN"
                )
                suite = task_database.lookup_single_collection(
                    extra_repository.suite, label=self.field
                )
                components = extra_repository.components
                if components is None:
                    if "components" not in suite.data:
                        raise TaskConfigError(
                            f"'components' not set for {extra_repository.suite}"
                        )
                    components = suite.data["components"]
                return ExtraExternalRepository(
                    # Ideally we'd use HTTPS, but that might require
                    # certificate setup within environments, and we know that
                    # our own repositories are signed, so HTTP should be good
                    # enough to use from workers for now.
                    url=(
                        f"http://{debusine_fqdn}"
                        f"/{suite.scope_name}/{suite.workspace_name}"
                    ),
                    suite=suite.name,
                    components=components,
                    signing_key=task_database.export_suite_signing_keys(
                        suite.collection_id
                    ),
                )
            case ExtraExternalRepository():
                return extra_repository
            case _ as unreachable:
                assert_never(unreachable)

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> list[ExtraExternalRepository] | None:
        # Prevent import loop
        from debusine.tasks import ExtraRepositoryMixin

        assert isinstance(task, ExtraRepositoryMixin)

        extra_repositories = self.get_field(task.data)
        if extra_repositories is None:
            return None
        return [
            self._resolve_extra_repository(task_database, extra_repository)
            for extra_repository in extra_repositories
        ]


class DebusineFQDNInput(TaskInput[str]):
    """Resolve to the Debusine FQDN."""

    serializer = ScalarSerializer(str)

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any,Any]",
        task_database: TaskDatabaseInterface,
    ) -> str:
        return task_database.get_server_setting("DEBUSINE_FQDN")


class BuildArchitectureInput(DataFieldInput[str, str]):
    """
    Build architecture for the task.

    This currently looks up a value in the task data, and uses a fallback value
    if it is not set.
    """

    serializer = ScalarSerializer(str)

    @override
    def resolve(
        self,
        task: "BaseExternalTask[Any, Any]",
        task_database: TaskDatabaseInterface,
    ) -> str:
        if arch := self.get_field(task.data):
            return arch
        return task_database.get_fallback_architecture()
