# Copyright 2024 The Debusine developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for classes in models.py."""

from unittest import TestCase

import debusine.artifacts.models as data_models


class EnumTests(TestCase):
    """Tests for model enums."""

    def test_enums_str(self):
        """Test enum stringification."""
        for el in data_models.DebianAutopkgtestResultStatus:
            with self.subTest(el=el):
                self.assertEqual(str(el), el.value)


class DebianSourcePackageTests(TestCase):
    """Test the DebianSourcePackage model."""

    def test_construct(self):
        """Test model constructor."""
        data = data_models.DebianSourcePackage(
            **{
                "name": "test-name",
                "version": "test-version",
                "type": "dpkg",
                "dsc_fields": {"key": "val"},
            }
        )

        self.assertEqual(data.name, "test-name")
        self.assertEqual(data.version, "test-version")
        self.assertEqual(data.type, "dpkg")
        self.assertEqual(data.dsc_fields, {"key": "val"})

    def test_dsc_fields_missing(self):
        """Test checking that dsc_fields is present."""
        error_msg = r"dsc_fields\s+field required \(type=value_error\.missing\)"

        with self.assertRaisesRegex(Exception, error_msg):
            data_models.DebianSourcePackage(
                **{
                    "name": "test-name",
                    "version": "test-version",
                    "type": "dpkg",
                }
            )
