# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""MMDebstrap Task, extending the SystemBootstrap ontology."""

from debusine.tasks._task_mixins import (
    FetchExecUploadMixin,
    TaskRunCommandMixin,
)
from debusine.tasks.systembootstrap import SystemBootstrap


class MmDebstrap(FetchExecUploadMixin, TaskRunCommandMixin, SystemBootstrap):
    """Implement MmDebstrap: extends the ontology SystemBootstrap."""

    def __init__(self, *args, **kwargs):
        """Initialize MmDebstrap."""
        super().__init__(*args, **kwargs)

        # Task MmDebstrap extends SystemBootstrap with a new property
        # in "bootstrap_options": "use_signed_by"
        self.TASK_DATA_SCHEMA["properties"]["bootstrap_options"]["properties"][
            "use_signed_by"
        ] = {"type": "boolean"}

        self.TASK_DATA_SCHEMA["properties"]["bootstrap_options"]["properties"][
            "variant"
        ]["enum"].extend(
            [
                "-",
                "apt",
                "custom",
                "debootstrap",
                "essential",
                "extract",
                "important",
                "required",
                "standard",
            ]
        )

    def configure(self, task_data):
        """Handle MmDebstrap configuration."""
        super().configure(task_data)

        self.data["bootstrap_options"].setdefault("use_signed_by", True)
