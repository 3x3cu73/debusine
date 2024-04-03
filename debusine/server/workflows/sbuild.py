# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Sbuild Workflow."""

from functools import cached_property
from typing import cast

from debusine.artifacts import SourcePackage
from debusine.db.models import Artifact, Collection, CollectionItem, WorkRequest
from debusine.server.collections import DebianEnvironmentsManager
from debusine.server.workflows.base import Workflow, WorkflowValidationError
from debusine.server.workflows.models import SbuildWorkflowData
from debusine.tasks.models import BackendType, SbuildData, TaskTypes


class SbuildWorkflow(Workflow[SbuildWorkflowData]):
    """Build a source package for all architectures of a target distribution."""

    TASK_NAME = "sbuild"

    @cached_property
    def source_package(self) -> Artifact:
        """Source package artifact."""
        artifact = Artifact.objects.get(pk=self.data.input.source_artifact_id)
        if artifact.category != "debian:source-package":
            raise ValueError(
                f"source artifact is type {artifact.category!r}"
                " instead of debian:source"
            )
        return artifact

    @cached_property
    def architectures(self) -> set[str]:
        """Architectures to build."""
        workflow_arches = set(self.data.architectures)

        artifact_data = SourcePackage.create_data(self.source_package.data)
        package_arches = set(
            artifact_data.dsc_fields.get("Architecture", ()).split()
        )
        if not package_arches:
            raise WorkflowValidationError("package architecture list is empty")

        # Intersect architectures with dsc_fields["Architecture"]
        target_architectures = workflow_arches & package_arches
        if not target_architectures:
            raise WorkflowValidationError(
                "workflow and package architecture lists do not match:"
                f" workflow: {', '.join(sorted(workflow_arches))}"
                f" package: {', '.join(sorted(package_arches))}"
            )

        return target_architectures

    @cached_property
    def environments_manager(self) -> DebianEnvironmentsManager:
        """Return the DebianEnvironmentsManager for the target_distribution."""
        vendor, codename = self.data.target_distribution.split(":", 1)
        try:
            environments = Collection.objects.get(
                category="debian:environments", name=vendor
            )
        except Collection.DoesNotExist:
            raise WorkflowValidationError(
                f"debian:environments collection not found"
                f" for vendor {vendor!r}"
            )
        return cast(DebianEnvironmentsManager, environments.manager)

    def _get_environment(self, architecture: str) -> CollectionItem | None:
        """Lookup an environment to build on the given architecture."""
        vendor, codename = self.data.target_distribution.split(":", 1)

        # TODO: tarball or image?
        if architecture == "all":
            lookup = f"image:{codename}:amd64"
        else:
            lookup = f"image:{codename}:{architecture}"
        return self.environments_manager.lookup(lookup)

    def validate_input(self) -> None:
        """Thorough validation of input data."""
        # Validate target_distribution
        if ":" not in self.data.target_distribution:
            raise WorkflowValidationError(
                "target_distribution must be in vendor:codename format"
            )

        # Artifact and architectures are validated by accessing
        # self.architectures
        self.architectures

        vendor, codename = self.data.target_distribution.split(":", 1)

        match self.data.backend:
            case BackendType.SCHROOT:
                # distribution = self.data.backend
                # TODO: does distribution match anything we can check?

                # TODO: validate that this is using valid architecture names
                # (depending on #310)
                pass
            case _:
                # Make sure we have environments for all architectures we need
                for arch in self.architectures:
                    env = self._get_environment(arch)
                    if env is None:
                        raise WorkflowValidationError(
                            "environment not found for "
                            f" {self.data.target_distribution!r} {arch!r}"
                        )
                    if env.child_type != env.Types.ARTIFACT:
                        raise WorkflowValidationError(
                            "environment for"
                            f" {self.data.target_distribution!r} {arch!r}"
                            f" has type {env.child_type}"
                            f" instead of {env.Types.ARTIFACT}"
                        )
                    assert env.artifact is not None
                    # TODO: tarball or image?
                    if env.artifact.category != "debian:system-image":
                        raise WorkflowValidationError(
                            "environment for"
                            f" {self.data.target_distribution!r} {arch!r}"
                            f" has category {env.artifact.category}"
                            " instead of debian:system-image"
                        )

    def populate(self) -> None:
        """Create sbuild WorkRequests for all architectures."""
        existing = WorkRequest.objects.filter(parent=self.work_request_instance)
        # TODO: add a method to WorkRequest to instantiate the task class
        # (after #348)
        existing_arches = {e.task_data["host_architecture"] for e in existing}

        if arches := self.architectures - existing_arches:
            match self.data.backend:
                case BackendType.SCHROOT:
                    self._populate_schroot(arches)
                case _:
                    self._populate_any(arches)

        # TODO: what if there are workrequests already created that we do not
        # need anymore? I'd leave them be, as deleting them is complicated.
        # Log something?

    def _populate_schroot(self, architectures: set[str]):
        vendor, codename = self.data.target_distribution.split(":", 1)

        for architecture in architectures:
            task_data = SbuildData(
                input=self.data.input,
                host_architecture=architecture,
                backend=self.data.backend,
                distribution=codename,
            )
            WorkRequest.objects.create(
                workspace=self.work_request_instance.workspace,
                parent=self.work_request_instance,
                created_by=self.work_request_instance.created_by,
                status=WorkRequest.Statuses.BLOCKED,
                task_type=TaskTypes.WORKER,
                task_name="sbuild",
                task_data=task_data.dict(),
            )

    def _populate_any(self, architectures: set[str]):
        for architecture in architectures:
            env = self._get_environment(architecture)
            assert env is not None
            assert env.artifact is not None

            task_data = SbuildData(
                input=self.data.input,
                host_architecture=architecture,
                environment=env.artifact.id,
                backend=self.data.backend,
            )
            WorkRequest.objects.create(
                workspace=self.work_request_instance.workspace,
                parent=self.work_request_instance,
                created_by=self.work_request_instance.created_by,
                status=WorkRequest.Statuses.BLOCKED,
                task_type=TaskTypes.WORKER,
                task_name="sbuild",
                task_data=task_data.dict(),
            )
