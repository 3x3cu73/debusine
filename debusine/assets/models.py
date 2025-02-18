# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Models used for asset data."""

import abc
from collections.abc import Generator
from enum import StrEnum
from typing import Any

try:
    import pydantic.v1 as pydantic
except ImportError:
    import pydantic as pydantic  # type: ignore


class DjangoChoicesEnum(StrEnum):
    """Enable a StrEnum to be used for a Django choices field."""

    @classmethod
    def choices(cls) -> Generator[tuple[str, str]]:
        """Return a Django model compatible set of choices."""
        for item in cls:
            yield (item.value, item.value)


class AssetCategory(DjangoChoicesEnum):
    """Possible asset categories."""

    CLOUD_PROVIDER_ACCOUNT = "debusine:cloud-provider-account"
    SIGNING_KEY = "debusine:signing-key"


class BaseAssetDataModel(pydantic.BaseModel, abc.ABC):
    """Base pydantic model for asset data and their components."""

    class Config:
        """Set up stricter pydantic Config."""

        validate_assignment = True
        extra = pydantic.Extra.forbid

    def __init_subclass__(cls, category: AssetCategory, **kwargs: Any) -> None:
        """Register subclass in _data_models."""
        super().__init_subclass__(**kwargs)
        _data_models[category] = cls


_data_models: dict[str, type[BaseAssetDataModel]] = {}


def asset_class_from_category(
    category: AssetCategory | str,
) -> type[BaseAssetDataModel]:
    """Look up the DataModel class for assets of category."""
    if category not in _data_models:
        raise ValueError(f"No data model for {category} exists.")
    return _data_models[category]


class KeyPurpose(DjangoChoicesEnum):
    """Choices for SigningKey.purpose."""

    UEFI = "uefi"
    OPENPGP = "openpgp"


class SigningKeyData(BaseAssetDataModel, category=AssetCategory.SIGNING_KEY):
    """Data for a debusine:signing-key asset."""

    purpose: KeyPurpose
    fingerprint: str
    public_key: str
    description: str | None


class CloudProvidersType(StrEnum):
    """Choices for CloudProviderAccountData.provider_type."""

    AWS = "aws"
    HETZNER = "hetzner"


class CloudProviderAccountData(
    BaseAssetDataModel, category=AssetCategory.CLOUD_PROVIDER_ACCOUNT
):
    """Data for a debusine:cloud-provider-account asset."""

    provider_type: CloudProvidersType
    name: str
    credentials: dict[str, Any]
    entry_points: dict[str, Any] | None = None
