# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Models used for artifact data."""

from typing import Any, Literal, Optional

try:
    import pydantic.v1 as pydantic
except ImportError:
    import pydantic as pydantic  # type: ignore


class ArtifactData(pydantic.BaseModel):
    """
    Base class for artifact data.

    Artifact data is encoded as JSON in the database and in the API, and it is
    modeled as a pydantic data structure in memory for both ease of access and
    validation.
    """

    class Config:
        """Set up stricter pedantic Config."""

        validate_assignment = True
        extra = pydantic.Extra.forbid

    def __getitem__(self, key: str):
        """Compatibility accessor for the old dict interface."""
        return getattr(self, key)

    def __setitem__(self, key: str, value: Any):
        """Compatibility accessor for the old dict interface."""
        setattr(self, key, value)

    def get(self, key: str, default=None):
        """Compatibility accessor for the old dict interface."""
        return getattr(self, key, default)

    def update(self, values: dict[str, Any]):
        """Compatibility accessor for the old dict interface."""
        for key, value in values.items():
            setattr(self, key, value)

    def dict(self, **kwargs) -> dict[str, Any]:
        """Use aliases by default when serializing."""
        kwargs.setdefault("by_alias", True)
        return super().dict(**kwargs)


class EmptyArtifactData(ArtifactData):
    """Placeholder type for artifacts that have empty data."""
