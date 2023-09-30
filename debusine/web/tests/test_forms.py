# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the forms."""
import textwrap

from django import forms
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils.datastructures import MultiValueDict

import yaml

from debusine.db.models import Artifact, Token, Workspace
from debusine.db.tests.test_models import FileHelpersMixin
from debusine.tasks import Task
from debusine.test import TestHelpersMixin
from debusine.web.forms import (
    ArtifactForm,
    BootstrapMixin,
    TokenForm,
    WorkRequestForm,
    WorkspaceChoiceField,
)


class BootstrapMixinForm(BootstrapMixin, forms.Form):
    """Class to test BootstrapMixinTestCase."""

    existing_class = "class1"
    char_field = forms.CharField()
    char_field_extra_class = forms.CharField(
        widget=forms.TextInput(attrs={"class": existing_class})
    )
    choice_field = forms.ChoiceField(choices=[("1", "One"), ("2", "Two")])
    choice_field_extra_class = forms.ChoiceField(
        choices=[], widget=forms.Select(attrs={"class": existing_class})
    )
    date_field = forms.DateField(
        widget=forms.DateInput(attrs={"class": existing_class})
    )
    file_field = forms.FileField()


class BootstrapMixinTests(TestCase):
    """Tests for BootstrapMixin."""

    @classmethod
    def setUpTestData(cls):
        """Set up common data for tests."""
        cls.form = BootstrapMixinForm()

    def test_charfield_bootstrap_class(self):
        """CharField has the correct Bootstrap class."""  # noqa: D403
        char_widget_class = self.form.fields["char_field"].widget.attrs.get(
            "class"
        )
        self.assertEqual(char_widget_class, "form-control")

    def test_charfield_bootstrap_class_add(self):
        """CharField has the correct classes."""  # noqa: D403
        char_widget_class = self.form.fields[
            "char_field_extra_class"
        ].widget.attrs.get("class")
        self.assertEqual(
            char_widget_class,
            f"{BootstrapMixinForm.existing_class} form-control",
        )

    def test_choicefield_bootstrap_class(self):
        """ChoiceField has the correct Bootstrap class."""  # noqa: D403
        choice_widget_class = self.form.fields["choice_field"].widget.attrs.get(
            "class"
        )
        self.assertEqual(choice_widget_class, "form-select")

    def test_choicefield_bootstrap_class_add(self):
        """ChoiceField has the correct classes."""  # noqa: D403
        choice_widget_class = self.form.fields[
            "choice_field_extra_class"
        ].widget.attrs.get("class")
        self.assertEqual(
            choice_widget_class,
            f"{BootstrapMixinForm.existing_class} form-select",
        )

    def test_filefield_bootstrap_class(self):
        """FileField has the correct Bootstrap class."""  # noqa: D403
        file_widget_class = self.form.fields["file_field"].widget.attrs.get(
            "class"
        )
        self.assertEqual(file_widget_class, "form-control")

    def test_datefield_retain_existing_class(self):
        """Test DateField retains its original class."""  # noqa: D403
        date_widget_class = self.form.fields['date_field'].widget.attrs.get(
            "class"
        )
        self.assertEqual(
            date_widget_class, f"{BootstrapMixinForm.existing_class}"
        )


class TokenFormTests(TestCase):
    """Tests for TokenForm."""

    @classmethod
    def setUpTestData(cls):
        """Initialize test objects."""
        cls.user = get_user_model().objects.create_user(
            username="testuser", password="testpass"
        )

    def test_form_initialization(self):
        """Form initialization set form.user."""
        form = TokenForm(user=self.user)
        self.assertEqual(form.user, self.user)
        self.assertTrue(form.fields["enabled"].initial)

    def test_form_save(self):
        """Form save the Token."""
        form = TokenForm({"comment": "Test Comment"}, user=self.user)
        self.assertTrue(form.is_valid())

        token = form.save()

        self.assertEqual(token.user, self.user)
        self.assertEqual(token.comment, "Test Comment")

    def test_form_save_commit_false(self):
        """Form does not save the token: commit=False."""
        form = TokenForm({"comment": "Test Comment"}, user=self.user)
        self.assertTrue(form.is_valid())

        token = form.save(commit=False)

        self.assertEqual(token.user, self.user)
        self.assertEqual(token.comment, "Test Comment")
        # Ensure token is not saved to the database yet
        with self.assertRaises(Token.DoesNotExist):
            Token.objects.get(comment="Test Comment")

    def test_form_validation(self):
        """Form return an error if the "comment" is not valid: too long."""
        form = TokenForm(
            {"comment": "x" * (Token.comment.field.max_length + 1)},
            user=self.user,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("comment", form.errors)

    def test_comment_allowed_empty(self):
        """Form validates if comment is empty."""
        form = TokenForm({"comment": ""}, user=self.user)
        self.assertTrue(form.is_valid())


class WorkRequestFormTests(TestCase):
    """Tests for WorkRequestForm."""

    @classmethod
    def setUpTestData(cls):
        """Initialize test objects."""
        cls.user = get_user_model().objects.create_user(
            username="testuser", password="testpass"
        )
        cls.workspace = Workspace.objects.first()

    def test_form_initialization(self):
        """Form initialization set form.user."""
        form = WorkRequestForm(user=self.user)
        self.assertEqual(form.user, self.user)

    def test_form_save_no_commit(self):
        """Save method is called without commiting to the DB."""
        task_name = "sbuild"
        task_data = textwrap.dedent(
            """
        build_components:
        - any
        - all
        distribution: stable
        host_architecture: amd64
        input:
            source_package_url: http://deb.debian.org/debian/pool/main/h/hello-traditional/hello-traditional_2.10-6.dsc
        """  # noqa: E501
        )

        form = WorkRequestForm(
            {
                "workspace": self.workspace,
                "task_name": task_name,
                "task_data": task_data,
            },
            user=self.user,
        )
        self.assertTrue(form.is_valid())

        work_request = form.save(commit=False)

        self.assertEqual(work_request.workspace, self.workspace)
        self.assertEqual(work_request.created_by, self.user)
        self.assertEqual(work_request.task_name, task_name)
        self.assertEqual(work_request.task_data, yaml.safe_load(task_data))
        self.assertIsNone(work_request.id)

    def test_form_save_invalid_yaml(self):
        """Try to save the work request, YAML is invalid."""
        form = WorkRequestForm(
            {
                "workspace": self.workspace,
                "task_data": "sbuild",
                "data_yaml": ":",
            },
            user=self.user,
        )

        with self.assertRaises(ValueError):
            # The WorkRequest could not be created: data_yaml is invalid
            form.save(commit=False)

    def test_clean_data_yaml_raise_validation_error(self):
        """Raise forms.ValidationError: invalid data."""
        form = WorkRequestForm({"task_data": ":"}, user=self.user)

        self.assertFalse(form.is_valid())
        self.assertRegex(form.errors["task_data"][0], "^Invalid YAML")

    def test_clean_data_yaml_return_dictionary(self):
        """clean_data_yaml return parsed YAML in a dictionary."""
        task_data = {"a": "b"}
        form = WorkRequestForm(
            {
                "task_data": yaml.safe_dump(task_data),
                "task_name": "sbuild",
            },
            user=self.user,
        )

        form.is_valid()

        self.assertNotIn("task_data", form.errors)

        self.assertEqual(form.cleaned_data["task_data"], task_data)

    def test_clean_task_data_return_empty_dictionary(self):
        """clean_data_yaml return empty dictionary."""
        task_data = ""
        form = WorkRequestForm({"task_data": task_data}, user=self.user)

        form.is_valid()
        self.assertEqual(form.cleaned_data["task_data"], {})

    def test_form_use_workspace_choice_field(self):
        """
        Workspace field is of instance WorkspaceChoiceField.

        Sorting, label, etc. are tested in WorkspaceChoiceFieldTests.
        """
        form = ArtifactForm(user=self.user)
        self.assertIsInstance(form.fields["workspace"], WorkspaceChoiceField)

    def test_task_name(self):
        """The field "task_name" is a choice field with the expected names."""
        form = WorkRequestForm(user=self.user)

        task_names = [[name, name] for name in sorted(Task.task_names())]

        self.assertEqual(
            list(form.fields["task_name"].widget.choices), task_names
        )


class ArtifactFormTests(FileHelpersMixin, TestCase):
    """Tests for ArtifactForm."""

    @classmethod
    def setUpTestData(cls):
        """Initialize test objects."""
        cls.user = get_user_model().objects.create_user(
            username="testuser", password="testpass"
        )
        cls.form_data = {
            "category": "test",
            "workspace": Workspace.objects.first(),
        }

    def test_form_initialization(self):
        """Form initialization set form.user."""
        form = ArtifactForm(user=self.user)
        self.assertEqual(form.user, self.user)

    def test_form_save_set_created_by(self):
        """Form save(commit=False) set created_by."""
        form = ArtifactForm(data=self.form_data, user=self.user)
        form.is_valid()
        instance = form.save(commit=False)

        self.assertEqual(instance.created_by, self.user)

    def test_form_save_commit(self):
        """Form save(commit=True) set created_by and saves into the DB."""
        category = "Test category"
        workspace = Workspace.objects.first()
        files = [
            SimpleUploadedFile("file1.txt", b"contents1"),
            SimpleUploadedFile("file2.txt", b"contents2"),
        ]
        form_data = {
            "data": {
                "category": category,
                "workspace": workspace.id,
                "data": {"a": "b"},
            },
            "files": MultiValueDict({"files": files}),
        }

        form = ArtifactForm(**form_data, user=self.user)

        self.assertTrue(form.is_valid())

        artifact = form.save(commit=True)

        self.assertEqual(Artifact.objects.get(id=artifact.id), artifact)

        self.assertEqual(artifact.category, category)
        self.assertEqual(artifact.workspace, workspace)

        self.assertEqual(artifact.fileinartifact_set.count(), len(files))

        file_store = workspace.default_file_store.get_backend_object()

        for file_in_artifact, file_uploaded in zip(
            artifact.fileinartifact_set.order_by("id"), files
        ):
            self.assertEqual(file_in_artifact.path, file_uploaded.name)

            with file_store.get_stream(file_in_artifact.file) as file:
                file_uploaded.file.seek(0)
                content = file_uploaded.file.read()

                self.assertEqual(file.read(), content)

    def test_form_save_no_commit(self):
        """Form save(commit=False): not saved to the DB."""
        workspace = Workspace.objects.first()
        form_data = {
            "data": {
                "category": "test_category",
                "workspace": workspace.id,
                "data": {"a": "b"},
            },
            "files": {"files": SimpleUploadedFile("file.txt", b"content.txt")},
        }

        form = ArtifactForm(**form_data, user=self.user)

        self.assertTrue(form.is_valid())

        artifact = form.save(commit=False)

        # Returned artifact is not saved
        self.assertIsNone(artifact.id)

        # Nothing is saved
        self.assertEqual(Artifact.objects.count(), 0)

    def test_form_use_workspace_choice_field(self):
        """
        Workspace field is of instance WorkspaceChoiceField.

        Sorting, label, etc. are tested in WorkspaceChoiceFieldTests.
        """
        form = ArtifactForm(user=self.user)
        self.assertIsInstance(form.fields["workspace"], WorkspaceChoiceField)


class WorkspaceChoiceFieldTests(TestHelpersMixin, TestCase):
    """Tests for WorkspaceChoiceField."""

    @classmethod
    def setUpTestData(cls):
        """Initialize test objects."""
        cls.user = get_user_model().objects.create_user(
            username="testuser", password="testpass"
        )

    def test_label(self):
        """The label is the workspace name."""
        workspace_choice_field = WorkspaceChoiceField(user=self.user)

        labels = [
            label for value, label in workspace_choice_field.widget.choices
        ]

        self.assertEqual(
            labels,
            [
                workspace_choice_field.empty_label,
                Workspace.objects.first().name,
            ],
        )

    def test_order_by(self):
        """The field's queryset is ordered by name."""
        workspace_choice_field = WorkspaceChoiceField(user=None)

        self.assertEqual(
            workspace_choice_field.queryset.query.order_by, ("name",)
        )

    def test_choices_no_user(self):
        """Choices for if no user: only the public workspaces."""
        default_workspace = Workspace.objects.first()
        default_workspace.public = False
        default_workspace.save()

        workspace = self.create_workspace(name="It is public", public=True)

        workspace_choice_field = WorkspaceChoiceField(user=None)

        # Blank choice and public workspace
        self.assertEqual(
            list(workspace_choice_field.choices),
            [
                ("", workspace_choice_field.empty_label),
                (workspace.id, workspace.name),
            ],
        )

    def test_choices_with_user(self):
        """Private workspace included in the choices: user has access."""
        workspace = Workspace.objects.first()
        workspace.public = False
        workspace.save()

        workspace_choice_field = WorkspaceChoiceField(user=self.user)

        self.assertEqual(
            list(workspace_choice_field.choices),
            [
                ("", workspace_choice_field.empty_label),
                (workspace.pk, workspace.name),
            ],
        )
