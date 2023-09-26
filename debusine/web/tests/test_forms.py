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
from django.test import TestCase

import yaml

from debusine.db.models import Token, Workspace
from debusine.tasks import Task
from debusine.web.forms import BootstrapMixin, TokenForm, WorkRequestForm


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


class BootstrapMixinTestCase(TestCase):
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

    def test_datefield_retain_existing_class(self):
        """Test DateField retains its original class."""  # noqa: D403
        date_widget_class = self.form.fields['date_field'].widget.attrs.get(
            "class"
        )
        self.assertEqual(
            date_widget_class, f"{BootstrapMixinForm.existing_class}"
        )


class TokenFormTest(TestCase):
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
        task_data_yaml = textwrap.dedent(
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
                "task_data_yaml": task_data_yaml,
            },
            user=self.user,
        )
        self.assertTrue(form.is_valid())

        work_request = form.save(commit=False)

        self.assertEqual(work_request.workspace, self.workspace)
        self.assertEqual(work_request.created_by, self.user)
        self.assertEqual(work_request.task_name, task_name)
        self.assertEqual(work_request.task_data, yaml.safe_load(task_data_yaml))
        self.assertIsNone(work_request.id)

    def test_form_save_invalid_yaml(self):
        """Try to save the work request, YAML is invalid."""
        form = WorkRequestForm(
            {
                "workspace": self.workspace,
                "task_name": "sbuild",
                "task_data_yaml": ":",
            },
            user=self.user,
        )

        with self.assertRaises(ValueError):
            # The WorkRequest could not be created: task_data_yaml is invalid
            form.save(commit=False)

    def test_clean_task_data_yaml_raise_validation_error(self):
        """Raise forms.ValidationError: invalid data."""
        form = WorkRequestForm({"task_data_yaml": ":"}, user=self.user)

        self.assertFalse(form.is_valid())
        self.assertRegex(form.errors["task_data_yaml"][0], "^Invalid YAML")

    def test_clean_task_data_yaml_return_dictionary(self):
        """clean_task_data_yaml return parsed YAML in a dictionary."""
        task_data = {"a": "b"}
        form = WorkRequestForm(
            {
                "task_data_yaml": yaml.safe_dump(task_data),
                "task_name": "sbuild",
            },
            user=self.user,
        )

        form.is_valid()

        self.assertNotIn("task_data_yaml", form.errors)

        self.assertEqual(form.cleaned_data["task_data_yaml"], task_data)

    def test_clean_task_data_return_empty_dictionary(self):
        """clean_task_data_yaml return empty dictionary."""
        task_data = ""
        form = WorkRequestForm({"task_data_yaml": task_data}, user=self.user)

        form.is_valid()
        self.assertEqual(form.cleaned_data["task_data_yaml"], {})

    def test_workspace_field_queryset_ordering(self):
        """The field "workspace" is ordered by name."""
        form = WorkRequestForm(user=self.user)

        self.assertEqual(
            form.fields["workspace"].queryset.query.order_by, ("name",)
        )

    def test_workspace_label(self):
        """The field "workspace" has the name as labels."""
        form = WorkRequestForm(user=self.user)

        labels = [
            label for value, label in form.fields["workspace"].widget.choices
        ]

        self.assertEqual(
            labels,
            [
                form.fields["workspace"].empty_label,
                Workspace.objects.first().name,
            ],
        )

    def test_task_name(self):
        """The field "task_name" is a choice field with the expected names."""
        form = WorkRequestForm(user=self.user)

        task_names = [[name, name] for name in sorted(Task.task_names())]

        self.assertEqual(
            list(form.fields["task_name"].widget.choices), task_names
        )
