# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine Web forms."""
from django.forms import CharField, ChoiceField, ModelForm, Textarea, forms

import yaml

from debusine.db.models import Token, WorkRequest, Workspace
from debusine.tasks import Task


class BootstrapMixin:
    """
    Mixin that adjusts the CSS classes of form fields with Bootstrap's UI.

    This mixin is intended to be used in combination with Django's form classes.
    """

    def __init__(self, *args, **kwargs):
        """Initialize the mixin."""
        super().__init__(*args, **kwargs)
        self._adjust_bootstrap_classes()

    def _adjust_bootstrap_classes(self):
        """Adjust the CSS classes of form fields to be Bootstrap-compatible."""
        for field_name, field in self.fields.items():
            existing_class = field.widget.attrs.get("class", "")
            bootstrap_class = None

            if isinstance(field, ChoiceField):
                bootstrap_class = "form-select"
            elif isinstance(field, CharField):
                bootstrap_class = "form-control"

            if bootstrap_class:
                field.widget.attrs[
                    "class"
                ] = f"{existing_class} {bootstrap_class}".strip()


class TokenForm(BootstrapMixin, ModelForm):
    """Form for creating or editing a token."""

    def __init__(self, *args, **kwargs):
        """Initialize TokenForm."""
        self.user = kwargs.pop("user")
        super().__init__(*args, **kwargs)

        if not self.instance.pk:
            # New instance (not loaded from the DB). Set defaults
            self.fields["enabled"].initial = True

    def save(self, commit=True):
        """Save TokenForm."""
        instance = super().save(commit=False)

        instance.user = self.user

        if commit:
            instance.save()

        return instance

    class Meta:
        model = Token
        fields = ["comment", "enabled"]

        labels = {
            "comment": "Comment",
        }


class WorkRequestForm(BootstrapMixin, ModelForm):
    """Form for creating a Work Request."""

    task_data_yaml = CharField(widget=Textarea, required=False)
    task_name = ChoiceField(
        choices=lambda: [[name, name] for name in sorted(Task.task_names())]
    )

    def __init__(self, *args, **kwargs):
        """Initialize WorkRequestForm."""
        self.user = kwargs.pop("user")

        super().__init__(*args, **kwargs)

        self.fields["workspace"].queryset = Workspace.objects.all().order_by(
            "name"
        )
        self.fields["workspace"].label_from_instance = lambda obj: obj.name

    def clean_task_data_yaml(self) -> dict:
        """Convert YAML input to JSON."""
        task_data_yaml = self.cleaned_data.get("task_data_yaml")

        try:
            task_data = yaml.safe_load(task_data_yaml)
        except yaml.YAMLError as exc:
            raise forms.ValidationError(f"Invalid YAML: {exc}")

        return {} if task_data is None else task_data

    def save(self, commit=True):
        """Save the work request."""
        instance = super().save(commit=False)
        instance.task_data = self.cleaned_data["task_data_yaml"]
        instance.created_by = self.user

        if commit:
            instance.save()

        return instance

    class Meta:
        model = WorkRequest
        fields = ["workspace", "task_name", "task_data_yaml"]
