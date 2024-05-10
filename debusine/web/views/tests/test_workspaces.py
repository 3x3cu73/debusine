# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the workspace views."""

from django.test import TestCase
from django.urls import reverse

import lxml.objectify

from rest_framework import status

from debusine.db.models import Workspace
from debusine.test import TestHelpersMixin
from debusine.web.views.tests.utils import ViewTestMixin


class WorkspaceViewsTests(ViewTestMixin, TestHelpersMixin, TestCase):
    """Tests for Workspace views."""

    @classmethod
    def setUpTestData(cls):
        """Set up a database layout for views."""
        cls.workspace = Workspace.objects.create_with_name(
            name="test", public=True
        )
        cls.collection = cls.create_collection(
            "test", "debusine:workflow-internal", workspace=cls.workspace
        )

    def test_list(self):
        """Test workspace list view."""
        response = self.client.get(reverse("workspaces:list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertHTMLValid(response)

    def test_detail(self):
        """Test workspace detail view."""
        response = self.client.get(
            reverse("workspaces:detail", kwargs={"wname": "test"})
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertHTMLValid(response)
