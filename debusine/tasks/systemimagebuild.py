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

from debusine.tasks import RunCommandTask
from debusine.tasks.systembootstrap import SystemBootstrap


class SystemImageBuild(abc.ABC, RunCommandTask):
    """Implement ontology SystemImageBuild."""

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
