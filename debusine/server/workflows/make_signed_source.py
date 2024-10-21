# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Make signed source workflow."""
from debusine.artifacts.models import (
    ArtifactCategory,
    CollectionCategory,
    KeyPurpose,
)
from debusine.db.models import WorkRequest
from debusine.server.collections.lookup import lookup_multiple
from debusine.server.workflows import Workflow
from debusine.server.workflows.models import (
    MakeSignedSourceWorkflowData,
    MakeSignedSourceWorkflowDynamicData,
    SbuildWorkflowData,
    WorkRequestWorkflowData,
)
from debusine.signing.tasks.models import SignData
from debusine.tasks.models import (
    AssembleSignedSourceData,
    BackendType,
    ExtractForSigningData,
    ExtractForSigningInput,
    LookupMultiple,
    LookupSingle,
    SbuildInput,
)
from debusine.tasks.server import TaskDatabaseInterface


class MakeSignedSourceWorkflow(
    Workflow[MakeSignedSourceWorkflowData, MakeSignedSourceWorkflowDynamicData]
):
    """Make signed sources."""

    TASK_NAME = "make_signed_source"

    def __init__(self, work_request: WorkRequest):
        """Instantiate a Workflow with its database instance."""
        super().__init__(work_request)

    def compute_dynamic_data(
        self, task_database: TaskDatabaseInterface
    ) -> MakeSignedSourceWorkflowDynamicData:
        """Resolve lookups for this workflow."""
        return MakeSignedSourceWorkflowDynamicData(
            binary_artifacts_ids=task_database.lookup_multiple_artifacts(
                self.data.binary_artifacts
            ),
            signing_template_artifacts_ids=(
                task_database.lookup_multiple_artifacts(
                    self.data.signing_template_artifacts
                )
            ),
            sbuild_build_logs_collection_id=(
                task_database.lookup_single_collection(
                    self.data.sbuild_build_logs_collection,
                    CollectionCategory.PACKAGE_BUILD_LOGS,
                )
            ),
        )

    def populate(self) -> None:
        """Create work requests and sub-workflows."""
        environment = f"{self.data.vendor}/match:codename={self.data.codename}"

        architectures = self._extract_architectures(
            self.data.signing_template_artifacts
        ).intersection(self._extract_architectures(self.data.binary_artifacts))

        architectures = architectures.intersection(self.data.architectures)

        for arch in architectures:
            signing_templates_lookup = self.filter_artifact_lookup(
                self.data.signing_template_artifacts, (arch,)
            )

            binary_artifacts_lookups = self.filter_artifact_lookup(
                self.data.binary_artifacts,
                (arch, "all"),
            )

            for signing_template_lookup in signing_templates_lookup:
                extracted = self._populate_extract_for_signing(
                    template_artifact=signing_template_lookup,
                    binary_artifacts=binary_artifacts_lookups,
                    environment=environment,
                    architecture=arch,
                )

                signed = self._populate_sign(
                    purpose=self.data.purpose,
                    unsigned=extracted,
                    key=self.data.key,
                    extracted=extracted,
                    architecture=arch,
                )

                assembled = self._populate_assemble_signed_source(
                    environment=environment,
                    template=signing_template_lookup,
                    signed=signed,
                    architecture=arch,
                )

                target_distribution = f"{self.data.vendor}:{self.data.codename}"

                sbuild_architectures = sorted(architectures | {"all"})
                self._populate_sbuild_workflow(
                    assembled=assembled,
                    target_distribution=target_distribution,
                    backend=self.data.sbuild_backend,
                    architectures=sbuild_architectures,
                    build_logs_collection=(
                        self.data.sbuild_build_logs_collection
                    ),
                    architecture=arch,
                )

    def _extract_architectures(self, lookup: LookupMultiple) -> set[str]:
        """
        Return set with all the architectures from lookup.

        The architectures are extracted from each lookup result.
        """
        # This is to allow the lookups (self.data.binary_artifacts,
        # self.data.signing_template_artifacts) to be something that
        # resolves to an artifact; or something that resolves to a
        # collection item
        results = lookup_multiple(
            lookup,
            self.workspace,
            user=self.work_request.created_by,
            workflow_root=self.work_request.get_workflow_root(),
        )

        return {self.lookup_result_architecture(result) for result in results}

    def _populate_extract_for_signing(
        self,
        *,
        template_artifact: LookupSingle,
        binary_artifacts: LookupMultiple,
        environment: str,
        architecture: str,
    ) -> LookupSingle:
        """
        Create work request for ExtractForSigning.

        :returns: Lookup of the extracted artifact in the collection.
        """
        wr = self.work_request_ensure_child(
            task_name="extractforsigning",
            task_data=ExtractForSigningData(
                environment=environment,
                input=ExtractForSigningInput(
                    template_artifact=template_artifact,
                    binary_artifacts=binary_artifacts,
                ),
            ).dict(exclude_unset=True),
            workflow_data=WorkRequestWorkflowData(
                display_name=f"Extract for signing {architecture}",
                step=f"extract-for-signing-{architecture}",
            ),
        )
        self.requires_artifact(wr, template_artifact)
        self.requires_artifact(wr, binary_artifacts)

        artifact_name = f"extracted-for-signing-{architecture}"
        self.provides_artifact(
            wr, ArtifactCategory.SIGNING_INPUT, artifact_name
        )
        return f"internal@collections/name:{artifact_name}"

    def _populate_sign(
        self,
        *,
        purpose: KeyPurpose,
        unsigned: LookupSingle,
        key: LookupSingle,
        extracted: LookupSingle,
        architecture: str,
    ) -> LookupSingle:
        """
        Create work request for Signing.

        :returns: Lookup of the signed artifact in the collection.
        """
        wr = self.work_request_ensure_child(
            task_name="sign",
            task_data=SignData(
                purpose=purpose, unsigned=unsigned, key=key
            ).dict(exclude_unset=True),
            workflow_data=WorkRequestWorkflowData(
                display_name=f"Sign {architecture}",
                step=f"sign-{architecture}",
            ),
        )

        self.requires_artifact(wr, extracted)

        artifact_name = f"signed-{architecture}"
        self.provides_artifact(
            wr, ArtifactCategory.SIGNING_OUTPUT, artifact_name
        )
        return f"internal@collections/name:{artifact_name}"

    def _populate_assemble_signed_source(
        self,
        *,
        environment: str,
        template: LookupSingle,
        signed: LookupSingle,
        architecture: str,
    ) -> LookupSingle:
        """
        Create work request for assembling the signed source.

        :returns: Lookup of the assembled signed artifact
        """
        wr = self.work_request_ensure_child(
            task_name="assemblesignedsource",
            task_data=AssembleSignedSourceData(
                environment=environment,
                template=template,
                signed=LookupMultiple.parse_obj([signed]),
            ).dict(exclude_unset=True),
            workflow_data=WorkRequestWorkflowData(
                display_name=f"Assemble signed source {architecture}",
                step=f"assemble-signed-source-{architecture}",
            ),
        )

        self.requires_artifact(wr, signed)

        artifact_name = f"signed-source-{architecture}"
        self.provides_artifact(
            wr, ArtifactCategory.SOURCE_PACKAGE, artifact_name
        )
        return f"internal@collections/name:{artifact_name}"

    def _populate_sbuild_workflow(
        self,
        assembled: LookupSingle,
        target_distribution: str,
        backend: BackendType,
        architectures: list[str],
        build_logs_collection: LookupSingle | None,
        architecture: str,
    ) -> None:
        """Populate SbuildWorkflow."""
        wr = self.work_request_ensure_child(
            task_name="sbuildworkflow",
            task_data=SbuildWorkflowData(
                prefix="signed-source/",
                input=SbuildInput(source_artifact=assembled),
                target_distribution=target_distribution,
                backend=backend,
                architectures=architectures,
                build_logs_collection=build_logs_collection,
            ).dict(exclude_unset=True),
            workflow_data=WorkRequestWorkflowData(
                display_name=f"Sbuild {architecture}",
                step=f"sbuild-{architecture}",
            ),
        )

        self.requires_artifact(wr, assembled)

    def get_label(self) -> str:
        """Return the task label."""
        return "run sign source"
