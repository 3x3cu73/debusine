# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Functions for rendering input fields."""

from collections.abc import Generator
from typing import Any, override

from django.template.context import Context
from django.utils.html import format_html
from django.utils.safestring import SafeString

import debusine.db.tasks.inputs as dbinputs
from debusine.artifacts.models import ArtifactCategory
from debusine.db.models import Artifact, Collection
from debusine.db.models.artifacts import (
    ARTIFACT_CATEGORY_ICON_NAMES,
    ARTIFACT_CATEGORY_SHORT_NAMES,
)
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

# <span class="bi bi-{{ artifact|artifact_icon_name }}"></span>
# {{ artifact|artifact_category_label|capfirst }}


def render_artifact(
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

    if category := ARTIFACT_CATEGORY_SHORT_NAMES.get(
        ArtifactCategory(value.category)
    ):
        category = category.capitalize()
    else:
        category = value.category
    result: SafeString = format_html(
        "<td><span class='bi bi-{icon}'> {category}</span></td>",
        icon=ARTIFACT_CATEGORY_ICON_NAMES.get(
            ArtifactCategory(value.category), "file"
        ),
        category=category,
    )
    if artifact is not None:
        result += format_html(
            """
            <td><a href="{url}">{label}</a></td>
            """,
            url=artifact.get_absolute_url(),
            id=artifact.id,
            label=artifact.get_label(),
        )
    else:
        result += format_html("<td>#{id}</td>", id=value.artifact_id)

    # TODO: highlight value.data as YAML in a tooltip or popup?
    return result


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

    result: SafeString = format_html(
        "<td>{category}</td>", category=value.category
    )
    if collection is not None:
        result += format_html(
            """<td><a href="{url}">{name}@{category}</a></td>""",
            url=collection.get_absolute_url(),
            id=collection.id,
            name=collection.name,
            category=collection.category,
        )
    else:
        result += format_html(
            """<td>#{id} {name}@{category}</td>""",
            id=value.collection_id,
            name=value.name,
            category=value.category,
        )

    # TODO: highlight value.data as YAML in a tooltip or opopup?
    return result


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

    def get_name_tooltip_text(self) -> str:
        """Get the text for the tooltip on the field name."""
        title = f"Defined as '{self.name}'"
        if self.help_text:
            title += f".\n{self.help_text.rstrip()}"
        return title

    def render_name(self) -> SafeString:
        """Render the name of this input field."""
        return format_html(
            """<span title="{title}">{name}</span>""",
            title=self.get_name_tooltip_text(),
            name=self.verbose_name,
        )

    def render_value_rows(self) -> Generator[SafeString]:
        """Render the rows for the field value."""
        serialized = self.field.serialize_value(self.value)
        yield format_html(
            "<td colspan='2'>{value}</td>", value=highlight_as_yaml(serialized)
        )

    @override
    def render(self, context: Context) -> str:
        result = SafeString()
        rows = list(self.render_value_rows(context))
        first = True
        for row in rows:
            result += SafeString("<tr>")
            if first:
                result += format_html(
                    "<td{rowspan}>{name}</td>",
                    rowspan="" if len(rows) == 1 else f" rowspan='{len(rows)}'",
                    name=self.render_name(),
                )
            result += row
            result += SafeString("</tr>")
            first = False
        return result


class StringInputFieldWidget(InputFieldWidget[str | None]):
    """Widget for string values."""

    @override
    def render_value_rows(self, context: Context) -> Generator[SafeString]:
        yield format_html("<td colspan='2'>{value}</td>", value=self.value)


class ArtifactInputFieldWidget(InputFieldWidget[ArtifactInfo | None]):
    """Widget for ArtifactInfo values."""

    @override
    def get_name_tooltip_text(self) -> str:
        text = super().get_name_tooltip_text()
        text += f"\nTask input field: {self.value.label}"
        text += f"\nLookup: {self.value.lookup}"
        return text

    @override
    def render_value_rows(self, context: Context) -> Generator[SafeString]:
        if self.value is None:
            return
        yield render_artifact(self.value)


class ArtifactInputListFieldWidget(InputFieldWidget[list[ArtifactInfo]]):
    """Widget for list[ArtifactInfo] values."""

    @override
    def get_name_tooltip_text(self) -> str:
        text = super().get_name_tooltip_text()
        if self.value:
            text += f"\nTask input field: {self.value[0].label}"
            for idx, value in enumerate(self.value):
                text += f"\nLookup[{idx}]: {value.lookup}"
        return text

    @override
    def render_value_rows(self, context: Context) -> Generator[SafeString]:
        if not self.value:
            return
        for value in self.value:
            yield render_artifact(value)


class InputArtifactMultipleFieldWidget(InputFieldWidget[InputArtifactMultiple]):
    """Widget for InputArtifactMultiple values."""

    @override
    def get_name_tooltip_text(self) -> str:
        text = super().get_name_tooltip_text()
        text += f"\nTask input field: {self.value.label}"
        text += f"\nLookup: {self.value.lookup}"
        return text

    @override
    def render_value_rows(self, context: Context) -> Generator[SafeString]:
        if not self.value.artifacts:
            return
        for value in self.value.artifacts:
            yield render_artifact(value)


class CollectionInputFieldWidget(
    InputFieldWidget[InputCollectionSingle | None]
):
    """Widget for InputCollectionSingle values."""

    @override
    def get_name_tooltip_text(self) -> str:
        text = super().get_name_tooltip_text()
        text += f"\nTask input field: {self.value.label}"
        text += f"\nLookup: {self.value.lookup}"
        return text

    @override
    def render_value_rows(self, context: Context) -> Generator[SafeString]:
        if self.value is None:
            return
        yield render_collection(self.value)


class ExtraExternalRepositoryFieldWidget(
    InputFieldWidget[list[ExtraExternalRepository] | None]
):
    """Widget for ExtraExternalRepositoryFieldWidget values."""

    @override
    def render_value_rows(self, context: Context) -> Generator[SafeString]:
        if self.value is None:
            return
        for repo in self.value:
            yield format_html(
                """
                <td colspan='2'>
                <details>
                <summary>deb {url} {suite} {components}</summary>
                <pre>{repo}</pre>
                </details>
                </td>
                """,
                url=repo.url,
                suite=repo.suite,
                components=" ".join(repo.components) if repo.components else "",
                repo=repo.as_deb822_source(),
            )


class UnresolvedFieldWidget(InputFieldWidget[None]):
    """Widget for unresolved fields."""

    @override
    def render_value_rows(self, context: Context) -> Generator[SafeString]:
        yield SafeString("<td colspan='2'>unresolved</td>")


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
