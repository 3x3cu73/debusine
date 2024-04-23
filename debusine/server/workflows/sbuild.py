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
from typing import assert_never, cast

from debusine.artifacts import SourcePackage
from debusine.db.models import Artifact, Collection, CollectionItem, WorkRequest
from debusine.server.collections import DebianEnvironmentsManager
from debusine.server.workflows.base import Workflow, WorkflowValidationError
from debusine.server.workflows.models import (
    SbuildWorkflowData,
    WorkRequestWorkflowData,
)
from debusine.tasks.models import BackendType, SbuildData


class SbuildWorkflow(Workflow[SbuildWorkflowData]):
    """Build a source package for all architectures of a target distribution."""

    TASK_NAME = "sbuild"

    def __init__(self, work_request: "WorkRequest"):
        """Instantiate a Workflow with its database instance."""
        super().__init__(work_request)
        if self.data.backend == BackendType.AUTO:
            self.data.backend = BackendType.UNSHARE

    @cached_property
    def source_package(self) -> Artifact:
        """Source package artifact."""
        artifact = Artifact.objects.get(pk=self.data.input.source_artifact_id)
        if artifact.category != "debian:source-package":
            raise ValueError(
                f"source artifact is type {artifact.category!r}"
                " instead of debian:source-package"
            )
        return artifact

    @cached_property
    def architectures(self) -> set[str]:
        """Architectures to build."""
        workflow_arches = set(self.data.architectures)

        artifact_data = SourcePackage.create_data(self.source_package.data)
        # TODO: support arch: any, os-any, any-cpu?
        package_arches = set(
            artifact_data.dsc_fields.get("Architecture", "").split()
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

    @cached_property
    def environment_type(self) -> str:
        """Return image or tarball based on backend."""
        assert self.data.backend != BackendType.SCHROOT
        assert self.data.backend != BackendType.AUTO

        match self.data.backend:
            case BackendType.QEMU | BackendType.INCUS_VM:
                return "image"
            case BackendType.UNSHARE | BackendType.INCUS_LXC:
                return "tarball"
            case _ as unreachable:
                assert_never(unreachable)

    def _get_environment(self, architecture: str) -> CollectionItem:
        """Lookup an environment to build on the given architecture."""
        vendor, codename = self.data.target_distribution.split(":", 1)
        envtype = self.environment_type

        if architecture == "all":
            lookup = f"{envtype}:{codename}:amd64"
        else:
            lookup = f"{envtype}:{codename}:{architecture}"

        env = self.environments_manager.lookup(lookup)
        if env is None:
            raise WorkflowValidationError(
                "environment not found for "
                f" {self.data.target_distribution!r} {architecture!r}"
            )
        if env.child_type != env.Types.ARTIFACT:
            raise WorkflowValidationError(
                "environment for"
                f" {self.data.target_distribution!r} {architecture!r}"
                f" has type {env.child_type}"
                f" instead of {env.Types.ARTIFACT}"
            )
        assert env.artifact is not None
        if env.artifact.category != f"debian:system-{envtype}":
            raise WorkflowValidationError(
                "environment for"
                f" {self.data.target_distribution!r} {architecture!r}"
                f" has category {env.artifact.category}"
                F" instead of debian:system-{envtype}"
            )

        return env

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
                # (if #310 is accepted)
                pass
            case _:
                # Make sure we have environments for all architectures we need
                for arch in self.architectures:
                    # Attempt to get the environment to validate its lookup
                    self._get_environment(arch)

    def populate(self) -> None:
        """Create sbuild WorkRequests for all architectures."""
        existing = WorkRequest.objects.filter(parent=self.work_request)
        existing_arches = {e.task_data["host_architecture"] for e in existing}

        # It is unlikely that there are workrequests already created that we do
        # not need anymore, and I cannot think of a scenario when that may
        # happen. Still, I'm leaving an assertion to catch it, so that if it
        # happens it can be detected and studied to figure out what corner case
        # has been hit and how to handle it
        assert not existing_arches - self.architectures

        if arches := self.architectures - existing_arches:
            match self.data.backend:
                case BackendType.SCHROOT:
                    self._populate_schroot(arches)
                case _:
                    self._populate_any(arches)

    def _populate_schroot(self, architectures: set[str]):
        """Create WorkRequests using the schroot backend."""
        assert self.work_request is not None

        vendor, codename = self.data.target_distribution.split(":", 1)
        backend = self.data.backend

        for architecture in sorted(architectures):
            task_data = SbuildData(
                input=self.data.input,
                host_architecture=architecture,
                backend=backend,
                distribution=codename,
            )
            self.work_request.create_child(
                status=WorkRequest.Statuses.BLOCKED,
                task_name="sbuild",
                task_data=task_data.dict(),
                workflow_data=WorkRequestWorkflowData(
                    display_name=f"Build {architecture}",
                    step=f"build-{architecture}",
                ),
            )

    def _populate_any(self, architectures: set[str]):
        """Create WorkRequests using non-schroot backends."""
        assert self.work_request is not None
        for architecture in sorted(architectures):
            env = self._get_environment(architecture)
            assert env is not None
            assert env.artifact is not None

            task_data = SbuildData(
                input=self.data.input,
                host_architecture=architecture,
                environment=env.artifact.id,
                backend=self.data.backend,
            )
            self.work_request.create_child(
                status=WorkRequest.Statuses.BLOCKED,
                task_name="sbuild",
                task_data=task_data.dict(),
                workflow_data=WorkRequestWorkflowData(
                    display_name=f"Build {architecture}",
                    step=f"build-{architecture}",
                ),
            )
