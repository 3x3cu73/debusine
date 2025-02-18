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
from typing import Annotated, Any, Literal, Union

try:
    import pydantic.v1 as pydantic
except ImportError:
    import pydantic as pydantic  # type: ignore


class AssetCategory(StrEnum):
    """Possible asset categories."""

    CLOUD_PROVIDER_ACCOUNT = "debusine:cloud-provider-account"
    SIGNING_KEY = "debusine:signing-key"

    @classmethod
    def choices(cls) -> Generator[tuple[str, str]]:
        """Return a Django model compatible set of choices."""
        for item in cls:
            yield (item.value, item.value)


class BaseAssetDataModel(pydantic.BaseModel, abc.ABC):
    """Base pydantic model for asset data and their components."""

    class Config:
        """Set up stricter pydantic Config."""

        validate_assignment = True
        extra = pydantic.Extra.forbid


class BaseRegisteredAssetDataModel(BaseAssetDataModel, abc.ABC):
    """An asset data model registered for use by `asset_class_from_category`."""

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


class KeyPurpose(StrEnum):
    """Choices for SigningKey.purpose."""

    UEFI = "uefi"
    OPENPGP = "openpgp"


class SigningKeyData(
    BaseRegisteredAssetDataModel, category=AssetCategory.SIGNING_KEY
):
    """Data for a debusine:signing-key asset."""

    purpose: KeyPurpose
    fingerprint: str
    public_key: str
    description: str | None


class CloudProvidersType(StrEnum):
    """Choices for CloudProviderAccountData.provider_type."""

    AWS = "aws"
    HETZNER = "hetzner"


class AWSProviderAccountConfiguration(BaseAssetDataModel):
    """Non-secret configuration for an AWS account."""

    region_name: str


class AWSProviderAccountCredentials(BaseAssetDataModel):
    """Secret credentials for an AWS account."""

    access_key_id: str
    secret_access_key: str


class AWSProviderAccountData(BaseAssetDataModel):
    """Data for a debusine:cloud-provider-account asset for AWS."""

    provider_type: Literal[CloudProvidersType.AWS] = CloudProvidersType.AWS
    name: str
    configuration: AWSProviderAccountConfiguration
    credentials: AWSProviderAccountCredentials


CloudProviderAccountData = Annotated[
    Union[AWSProviderAccountData], pydantic.Field(discriminator="provider_type")
]
_data_models[AssetCategory.CLOUD_PROVIDER_ACCOUNT] = CloudProviderAccountData
