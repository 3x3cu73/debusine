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
from typing import Any, Optional

try:
    import pydantic.v1 as pydantic
except ImportError:
    import pydantic as pydantic  # type: ignore

from debusine.tasks import BaseTaskData, RunCommandTask
from debusine.tasks.systembootstrap import (
    SystemBootstrap,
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


class Partition(BaseTaskData):
    """Partition definition."""

    size: int
    filesystem: str
    mountpoint: str = ""


_OUTPUT_SYSTEM_FILE = "image.tar.xz"


class DiskImage(BaseTaskData):
    """Disk image definition."""

    format: DiskImageFormat
    filename: str = _OUTPUT_SYSTEM_FILE
    kernel_package: Optional[str] = None
    bootloader: str
    partitions: list[Partition]

    # FIXME: pydantic 1 validators are class methods, and pydantic mandates the
    # first argument to be `cls`; however calling it anything other than `self`
    # makes flake8 complain about an unused argument
    @pydantic.validator("partitions")
    def _check_not_empty(cls, value: list[Any]) -> list[Any]:  # noqa: U100
        """Enforce a list to not be empty."""
        if not value:
            # FIXME: I have not found a way to test this, and at the same time
            # not found a guarantee in pydantic 1 documentation that a
            # mandatory list is always enforced as non-empty
            raise ValueError("list must not be empty")  # pragma: no cover
        return value


class SystemImageBuildData(BaseTaskData):
    """Base for in-memory class data for SystemImageBuild tasks."""

    bootstrap_options: SystemBootstrapOptions
    bootstrap_repositories: list[SystemBootstrapRepository]
    customization_script: Optional[str] = None
    disk_image: DiskImage


class SystemImageBuild(abc.ABC, RunCommandTask):
    """Implement ontology SystemImageBuild."""

    task_data_type = SystemImageBuildData
    data: SystemImageBuildData

    TASK_VERSION = 1
    _SBP = SystemBootstrap.TASK_DATA_SCHEMA["properties"]  # type: ignore
    TASK_DATA_SCHEMA = {
        "type": "object",
        "required": [
            "bootstrap_options",
            "bootstrap_repositories",
            "disk_image",
        ],
        "additionalProperties": False,
        "properties": {
            "bootstrap_options": _SBP["bootstrap_options"],
            "bootstrap_repositories": _SBP["bootstrap_repositories"],
            "customization_script": _SBP["customization_script"],
            "disk_image": {
                "type": "object",
                "additionalProperties": False,
                "required": ["format", "partitions"],
                "properties": {
                    "format": {
                        "type": "string",
                        "enum": [
                            "raw",
                            "qcow2",
                        ],
                    },
                    "filename": {"type": "string"},
                    "kernel_package": {"type": "string"},
                    "bootloader": {"type": "string"},
                    "partitions": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["size", "filesystem"],
                            "properties": {
                                "size": {"type": "integer"},
                                "filesystem": {"type": "string"},
                                "mountpoint": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
    }
