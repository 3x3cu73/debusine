# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Models used for artifact data."""

import enum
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
        """Set up stricter pydantic Config."""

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


class DebianPackageBuildLog(ArtifactData):
    """Data for debian:package-build-log artifacts."""

    source: str
    version: str
    filename: str


class DebianSourcePackage(ArtifactData):
    """Data for debian:source-package artifacts."""

    name: str
    version: str
    type: Literal["dpkg"]
    dsc_fields: dict[str, Any]


class DebianBinaryPackage(ArtifactData):
    """Data for debian:binary-package artifacts."""

    srcpkg_name: str
    srcpkg_version: str
    deb_fields: dict[str, Any]
    deb_control_files: list[str]


class DebianBinaryPackages(ArtifactData):
    """Data for debian:binary-packages artifacts."""

    srcpkg_name: str
    srcpkg_version: str
    version: str
    architecture: str
    packages: list[str]


class DebianSystemTarball(ArtifactData):
    """Data for debian:system-tarball artifacts."""

    filename: str
    vendor: str
    codename: str
    mirror: pydantic.AnyUrl
    variant: Optional[str]
    pkglist: dict[str, str]
    architecture: str
    with_dev: bool
    with_init: bool


class DebianSystemImage(DebianSystemTarball):
    """Data for debian:system-image artifacts."""

    image_format: Literal["raw", "qcow2"]
    filesystem: str
    size: int
    boot_mechanism: Literal["efi", "bios"]


class DebianLintian(ArtifactData):
    """Data for debian:lintian artifacts."""

    summary: dict[str, Any]


class DebianBlhc(ArtifactData):
    """Data for debian:blhc artifacts."""

    summary: str


# Convert to StrEnum on python 3.11+
class DebianAutopkgtestResultStatus(str, enum.Enum):
    """Possible values for status."""

    PASS = "PASS"
    FAIL = "FAIL"
    FLAKY = "FLAKY"
    SKIP = "SKIP"

    def __str__(self):
        """Use enum value as string representation."""
        return self.value


class DebianAutopkgtestResult(ArtifactData):
    """A single result for an autopkgtest test."""

    status: DebianAutopkgtestResultStatus
    details: Optional[str] = None


class DebianAutopkgtestSource(ArtifactData):
    """The source package for an autopkgtest run."""

    name: str
    version: str
    url: pydantic.AnyUrl


class DebianAutopkgtest(ArtifactData):
    """Data for debian:autopkgtest artifacts."""

    results: dict[str, DebianAutopkgtestResult]
    cmdline: str
    source_package: DebianAutopkgtestSource
    architecture: str
    distribution: str
