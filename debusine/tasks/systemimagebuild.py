# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Ontology definition of SystemImageBuild."""
import abc
import enum
from typing import Optional

try:
    import pydantic.v1 as pydantic
except ImportError:
    import pydantic as pydantic  # type: ignore

from debusine.tasks import BaseTaskData, BaseTaskDataModel, RunCommandTask
from debusine.tasks.systembootstrap import (
    SystemBootstrapOptions,
    SystemBootstrapRepository,
)


class DiskImageFormat(str, enum.Enum):
    """Possible disk image formats."""

    RAW = "raw"
    QCOW2 = "qcow2"

    def __str__(self):
        """Use enum value as string representation."""
        return self.value


class Partition(BaseTaskDataModel):
    """Partition definition."""

    size: int
    filesystem: str
    mountpoint: str = "none"


_OUTPUT_SYSTEM_FILE = "image.tar.xz"


class DiskImage(BaseTaskDataModel):
    """Disk image definition."""

    format: DiskImageFormat
    filename: str = _OUTPUT_SYSTEM_FILE
    kernel_package: Optional[str] = None
    bootloader: Optional[str] = None
    partitions: list[Partition] = pydantic.Field(min_items=1)


class SystemImageBuildData(BaseTaskData):
    """Base for in-memory class data for SystemImageBuild tasks."""

    bootstrap_options: SystemBootstrapOptions
    bootstrap_repositories: list[SystemBootstrapRepository]
    customization_script: Optional[str] = None
    disk_image: DiskImage


class SystemImageBuild(abc.ABC, RunCommandTask[SystemImageBuildData]):
    """Implement ontology SystemImageBuild."""

    TASK_VERSION = 1
