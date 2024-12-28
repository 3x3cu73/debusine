# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Test Asset data models."""

from unittest import TestCase

from debusine.assets import (
    AssetCategory,
    SigningKeyData,
    asset_class_from_category,
)


class TestAssetCategory(TestCase):
    """Tests for AssetCategory."""

    def test_choices(self) -> None:
        """Test that choices() returns a suitable output."""
        choices = list(AssetCategory.choices())
        self.assertTrue(len(choices) >= 1)
        self.assertIn(
            (AssetCategory.SIGNING_KEY, AssetCategory.SIGNING_KEY), choices
        )


class TestBaseAssetDataModel(TestCase):
    """Tests for BaseAssetDataModel."""

    def test_asset_class_from_category(self) -> None:
        """Test lookup of a known category."""
        model = asset_class_from_category(AssetCategory.SIGNING_KEY)
        self.assertEqual(model, SigningKeyData)

    def test_asset_class_from_category_unknown(self) -> None:
        """Test lookup of an unknown category."""
        with self.assertRaisesRegex(
            ValueError, r"No data model for unknown exists\."
        ):
            asset_class_from_category("unknown")
