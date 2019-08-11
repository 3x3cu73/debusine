# Copyright 2019 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the artifacts application."""

import uuid

from django.test import TestCase

from debusine.artifacts.models import Artifact


class ArtifactTests(TestCase):
    """Unit tests of the ``Artifact`` model."""

    def test_default_values_of_fields(self):
        """Define the fields of the models and test their default values."""
        artifact = Artifact()

        # kind has no default value, but it must be set to be valid
        self.assertEqual(artifact.kind, '')
        artifact.kind = 'sample-type'

        # name is a non-empty string... it defaults to some random UUID.
        self.assertIsInstance(artifact.name, str)
        self.assertNotEqual(artifact.name, '')
        uuid.UUID(artifact.name)  # Ensure it's a valid UUID

        # data is a JSON field defaulting to an empty dict
        self.assertIsInstance(artifact.data, dict)
        self.assertDictEqual(artifact.data, {})

        artifact.clean_fields()
        artifact.save()
