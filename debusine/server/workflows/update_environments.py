# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Workflow to update environments."""

import copy
from collections.abc import Sequence
from typing import Any

from debusine.db.models import WorkRequest
from debusine.server.workflows.base import Workflow
from debusine.server.workflows.models import (
    UpdateEnvironmentsWorkflowData,
    WorkRequestWorkflowData,
)
from debusine.tasks.models import (
    ActionTypes,
    ActionUpdateCollectionWithArtifacts,
    BaseTaskData,
    EventReactions,
    MmDebstrapData,
    SystemImageBuildData,
    TaskTypes,
)


class UpdateEnvironmentsWorkflow(Workflow[UpdateEnvironmentsWorkflowData]):
    """Build tarballs/images and add them to an environments collection."""

    TASK_NAME = "update_environments"

    def _find_groups(self) -> dict[str, WorkRequest]:
        """Find existing per-codename groups of work requests."""
        assert self.work_request is not None
        groups = {}
        for child in self.work_request.children.filter(
            task_type=TaskTypes.INTERNAL,
            task_name="synchronization_point",
            workflow_data_json__isnull=False,
        ):
            workflow_data = child.workflow_data
            assert workflow_data is not None
            groups[workflow_data.step] = child
        return groups

    def _find_mmdebstrap_children(
        self, parents: Sequence[WorkRequest]
    ) -> set[tuple[str, str, str | None]]:
        """
        Find existing `mmdebstrap` child work requests.

        These are represented as a set of `(architecture, codename,
        variant)` for each `mmdebstrap` child work request.
        """
        assert self.work_request is not None
        existing = set()
        for child in WorkRequest.objects.filter(
            parent__in=parents,
            task_type=TaskTypes.WORKER,
            task_name="mmdebstrap",
        ):
            task_data = MmDebstrapData(**child.task_data)
            action = child.event_reactions.on_success[0]
            assert action.action == ActionTypes.UPDATE_COLLECTION_WITH_ARTIFACTS
            assert action.variables is not None
            existing.add(
                (
                    task_data.bootstrap_options.architecture,
                    action.variables["codename"],
                    action.variables.get("variant"),
                )
            )
        return existing

    def _find_simplesystemimagebuild_children(
        self, parents: Sequence[WorkRequest]
    ) -> set[tuple[str, str, str | None]]:
        """
        Find existing `simplesystemimagebuild` child work requests.

        These are represented as a set of `(architecture, codename,
        variant)` for each `simplesystemimagebuild` child work request.
        """
        assert self.work_request is not None
        existing = set()
        for child in WorkRequest.objects.filter(
            parent__in=parents,
            task_type=TaskTypes.WORKER,
            task_name="simplesystemimagebuild",
        ):
            task_data = SystemImageBuildData(**child.task_data)
            action = child.event_reactions.on_success[0]
            assert action.action == ActionTypes.UPDATE_COLLECTION_WITH_ARTIFACTS
            assert action.variables is not None
            existing.add(
                (
                    task_data.bootstrap_options.architecture,
                    action.variables["codename"],
                    action.variables.get("variant"),
                )
            )
        return existing

    def _add_event_reaction(
        self,
        work_request: WorkRequest,
        *,
        category: str,
        vendor: str,
        codename: str,
        variant: str | None,
    ) -> None:
        """Add an update-collection-with-artifacts event reaction."""
        variables = {"codename": codename}
        if variant is not None:
            variables["variant"] = variant
        work_request.event_reactions = EventReactions(
            on_success=[
                ActionUpdateCollectionWithArtifacts(
                    collection=f"{vendor}@debian:environments",
                    variables=variables,
                    artifact_filters={"category": category},
                )
            ]
        )
        work_request.save()

    def _add_child(
        self,
        group: WorkRequest,
        task_name: str,
        task_data_class: type[BaseTaskData],
        template: dict[str, Any],
        *,
        category: str,
        display_name_prefix: str,
        vendor: str,
        codename: str,
        variant: str | None,
        architecture: str,
    ) -> None:
        """Create a child work request."""
        task_data = copy.deepcopy(template)
        task_data.setdefault("bootstrap_options", {})[
            "architecture"
        ] = architecture
        for repository in task_data.get("bootstrap_repositories", []):
            repository.setdefault("suite", codename)

        step = f"{task_name}-{codename}-{architecture}"
        display_name = f"{display_name_prefix} for {codename}/{architecture}"
        if variant is not None:
            step += f"-{variant}"
            display_name += f" ({variant})"

        wr = group.create_child(
            status=WorkRequest.Statuses.BLOCKED,
            task_name=task_name,
            task_data=task_data_class(**task_data).dict(exclude_unset=True),
            workflow_data=WorkRequestWorkflowData(
                step=step, display_name=display_name
            ),
        )
        self._add_event_reaction(
            wr,
            category=category,
            vendor=vendor,
            codename=codename,
            variant=variant,
        )

    def populate(self) -> None:
        """Create child work requests for all targets and architectures."""
        assert self.work_request is not None
        existing_groups = self._find_groups()
        existing_mmdebstrap = self._find_mmdebstrap_children(
            list(existing_groups.values())
        )
        existing_simplesystemimagebuild = (
            self._find_simplesystemimagebuild_children(
                list(existing_groups.values())
            )
        )

        for target in self.data.targets:
            step = target.codename
            if target.variant is not None:
                step += f"-{target.variant}"
            group = existing_groups.get(step)
            if group is None:
                existing_groups[step] = group = (
                    WorkRequest.objects.create_synchronization_point(
                        parent=self.work_request, step=step
                    )
                )
            for architecture in target.architectures:
                existing_tuple = (architecture, target.codename, target.variant)
                if (
                    target.mmdebstrap_template is not None
                    and existing_tuple not in existing_mmdebstrap
                ):
                    self._add_child(
                        group,
                        "mmdebstrap",
                        MmDebstrapData,
                        target.mmdebstrap_template,
                        category="debian:system-tarball",
                        display_name_prefix="Build tarball",
                        vendor=self.data.vendor,
                        codename=target.codename,
                        variant=target.variant,
                        architecture=architecture,
                    )
                if (
                    target.simplesystemimagebuild_template is not None
                    and existing_tuple not in existing_simplesystemimagebuild
                ):
                    self._add_child(
                        group,
                        "simplesystemimagebuild",
                        SystemImageBuildData,
                        target.simplesystemimagebuild_template,
                        category="debian:system-image",
                        display_name_prefix="Build image",
                        vendor=self.data.vendor,
                        codename=target.codename,
                        variant=target.variant,
                        architecture=architecture,
                    )
