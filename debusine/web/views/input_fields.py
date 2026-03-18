# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Functions for rendering input fields."""

from typing import Any, override

from django.template.context import Context
from django.utils.html import escape, format_html
from django.utils.safestring import SafeString

import debusine.db.tasks.inputs as dbinputs
from debusine.db.models import Artifact, Collection
from debusine.db.tasks import DBTask
from debusine.tasks.inputs import inputs
from debusine.tasks.models import (
    ArtifactInfo,
    BaseTaskInputArtifact,
    ExtraExternalRepository,
    InputArtifactMultiple,
    InputCollectionSingle,
)
from debusine.web.views.base import Widget
from debusine.web.views.view_utils import highlight_as_yaml


def render_base_artifact(
    value: BaseTaskInputArtifact, context: SafeString = SafeString()
) -> SafeString:
    """
    Render a BaseInputArtifactSingle.

    :param context: if provided, add it as context before the data
    """
    # Try to access a cached version of the artifact
    artifact: Artifact | None
    if (artifact := getattr(value, "_artifact", None)) is None:
        # If it fails, try to look it up
        try:
            artifact = Artifact.objects.get(pk=value.artifact_id)
            if hasattr(value, "_artifact"):
                value._artifact = artifact
        except Artifact.DoesNotExist:
            artifact = None

    if artifact is not None:
        name = format_html(
            """<a href="{url}">#{id} {label}</a>""",
            url=artifact.get_absolute_url(),
            id=artifact.id,
            label=artifact.get_label(),
        )
    else:
        name = format_html("""#{id}""", id=value.artifact_id)

    return format_html(
        """
        <details>
        <summary>{name} ({category})</summary>
        {context}
        {data}
        </details>
        """,
        name=name,
        category=value.category,
        context=context,
        data=(
            highlight_as_yaml(
                value.data.model_dump(mode="json", exclude_unset=True)
            )
            if value.data
            else "no artifact data"
        ),
    )


def render_artifact(value: ArtifactInfo) -> SafeString:
    """Render an ArtifactInfo."""
    context = format_html(
        "From lookup <b>{lookup}</b> in <tt>task_data.<b>{label}</b></tt>:",
        label=value.label,
        lookup=value.lookup,
    )
    return render_base_artifact(value, context)


def render_collection(value: InputCollectionSingle) -> SafeString:
    """Render an InputCollectionSingle."""
    # Try to access a cached version of the collection
    collection: Collection | None
    if (collection := getattr(value, "_collection", None)) is None:
        # If it fails, try to look it up
        try:
            collection = Collection.objects.get(pk=value.collection_id)
            if hasattr(value, "_collection"):
                value._collection = collection
        except Artifact.DoesNotExist:
            collection = None

    if collection is not None:
        name = format_html(
            """<a href="{url}">#{id} {name}@{category}</a>""",
            url=collection.get_absolute_url(),
            id=collection.id,
            name=collection.name,
            category=collection.category,
        )
    else:
        name = format_html(
            """#{id} {name}@{category}""",
            id=value.collection_id,
            name=value.name,
            category=value.category,
        )

    return format_html(
        """
        <details>
        <summary>{name} in {scope}/{workspace}</summary>
        From lookup <b>{lookup}</b> in <tt>task_data.<b>{label}</b></tt>:
        {data}
        </details>
        """,
        name=name,
        label=value.label,
        lookup=value.lookup,
        scope=value.scope_name,
        workspace=value.workspace_name,
        data=(
            highlight_as_yaml(value.data)
            if value.data
            else "no collection data"
        ),
    )


class InputFieldWidget[ValueType](Widget):
    """Base for widgets rendering the value of an input field."""

    def __init__(self, field: inputs.TaskInput[Any], value: ValueType) -> None:
        """
        Initialize common members.

        :param field: the input field
        :param value: the current value of the input field
        """
        self.name = field.name
        self.verbose_name = (
            field.verbose_name or field.name.replace("_", " ").capitalize()
        )
        self.help_text = field.help_text
        self.field = field
        self.value = value

    def as_name(self) -> SafeString:
        """Render the name of this input field."""
        title = f"Defined as '{self.name}'"
        if self.help_text:
            title += f".\n{self.help_text}"
        return format_html(
            """<span title="{title}">{name}</span>""",
            title=title,
            name=self.verbose_name,
        )

    @override
    def render(self, context: Context) -> str:
        serialized = self.field.serialize_value(self.value)
        return highlight_as_yaml(serialized)


class StringInputFieldWidget(InputFieldWidget[str | None]):
    """Widget for string values."""

    @override
    def render(self, context: Context) -> str:
        return escape(self.value)


class ArtifactInputFieldWidget(InputFieldWidget[ArtifactInfo | None]):
    """Widget for ArtifactInfo values."""

    @override
    def render(self, context: Context) -> str:
        if self.value is None:
            return SafeString("None")
        return render_artifact(self.value)


class ArtifactInputListFieldWidget(InputFieldWidget[list[ArtifactInfo]]):
    """Widget for list[ArtifactInfo] values."""

    @override
    def render(self, context: Context) -> str:
        if not self.value:
            return SafeString("None")
        result: SafeString = SafeString()
        for value in self.value:
            result += render_artifact(value)
        return result


class InputArtifactMultipleFieldWidget(InputFieldWidget[InputArtifactMultiple]):
    """Widget for InputArtifactMultiple values."""

    @override
    def render(self, context: Context) -> str:
        result: SafeString = format_html(
            "From lookup <b>{lookup}</b> in <tt>task_data.<b>{label}</b></tt>:",
            label=self.value.label,
            lookup=self.value.lookup,
        )
        if not self.value.artifacts:
            result += SafeString(" no artifacts")
        else:
            for value in self.value.artifacts:
                result += render_base_artifact(value)
        return result


class CollectionInputFieldWidget(
    InputFieldWidget[InputCollectionSingle | None]
):
    """Widget for InputCollectionSingle values."""

    @override
    def render(self, context: Context) -> str:
        if self.value is None:
            return SafeString("None")
        return render_collection(self.value)


class ExtraExternalRepositoryFieldWidget(
    InputFieldWidget[list[ExtraExternalRepository] | None]
):
    """Widget for ExtraExternalRepositoryFieldWidget values."""

    @override
    def render(self, context: Context) -> str:
        if self.value is None:
            return SafeString("None")
        result: SafeString = SafeString()
        for repo in self.value:
            result += format_html(
                """
                <details>
                <summary>deb {url} {suite} {components}</summary>
                <pre>{repo}</pre>
                </details>
                """,
                url=repo.url,
                suite=repo.suite,
                components=" ".join(repo.components) if repo.components else "",
                repo=repo.as_deb822_source(),
            )
        return result


class UnresolvedFieldWidget(InputFieldWidget[None]):
    """Widget for unresolved fields."""

    @override
    def render(self, context: Context) -> str:
        return SafeString("<i>unresolved</i>")


def get_widget(
    container: inputs.TaskFieldContainer, field: inputs.TaskInput[Any]
) -> InputFieldWidget[Any]:
    """Get the widget for an input field."""
    if not container.field_is_resolved(field.name):
        return UnresolvedFieldWidget(field, None)

    value = field.get_value(container)
    match field:
        case (
            inputs.SingleInput()
            | inputs.OptionalSingleInput()
            | inputs.EnvironmentInput()
            | inputs.OptionalEnvironmentInput()
            | dbinputs.ArtifactInput()
        ):
            return ArtifactInputFieldWidget(field, value)

        case inputs.SingleInputList():
            return ArtifactInputListFieldWidget(field, value)

        case inputs.MultiInput() | inputs.UploadArtifactsInput():
            return InputArtifactMultipleFieldWidget(field, value)

        case inputs.MultiInputList():
            # TODO: list[InputArtifactMultiple]
            return InputFieldWidget(field, value)

        case inputs.SuiteArchiveInput():
            # TODO: tuple[InputCollectionSingle, InputCollectionSingle | None]
            return InputFieldWidget(field, value)

        case inputs.ExtraRepositoriesInput():
            return ExtraExternalRepositoryFieldWidget(field, value)

        case inputs.DebusineFQDNInput() | inputs.BuildArchitectureInput():
            return StringInputFieldWidget(field, value)

        case (
            dbinputs.CollectionInput() | dbinputs.TaskConfigurationCollection()
        ):
            return CollectionInputFieldWidget(field, value)

        case _:
            return InputFieldWidget(field, value)


def get_input_field_widgets(
    task: DBTask[Any, Any],
) -> list[InputFieldWidget[Any]]:
    """Get the widget to render a task's input fields."""
    results: list[InputFieldWidget[Any]] = []

    for cont, field in sorted(task.iter_all_fields(), key=lambda x: x[1].name):
        results.append(get_widget(cont, field))

    return results
