# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for database interaction for worker tasks on the server."""

from collections.abc import Callable
from contextlib import ExitStack
from typing import Any, ClassVar, Self, cast
from unittest import mock

from pgpy import PGPKey, PGPKeyring
from pgpy.constants import EllipticCurveOID, PubKeyAlgorithm

from debusine.artifacts.models import ArtifactCategory, CollectionCategory
from debusine.assets.models import KeyPurpose
from debusine.client.models import RelationType
from debusine.db.context import context
from debusine.db.models import Artifact, ArtifactRelation, WorkRequest
from debusine.db.playground import scenarios
from debusine.db.tasks import DBWorkerProxyTask
from debusine.db.tasks.resolver import DBFieldResolver
from debusine.tasks import BaseExternalTask, BaseTaskWithExecutor
from debusine.tasks.executors import ExecutorImageCategory
from debusine.tasks.inputs import inputs
from debusine.tasks.inputs.resolver import FieldResolver
from debusine.tasks.models import (
    BackendType,
    InputCollectionSingle,
    LookupMultiple,
)
from debusine.test.django import TestCase
from debusine.test.test_utils import create_system_tarball_data


class MockResolveToTask(ExitStack):
    """Mock TaskInput.resolve_to_task to track invocations."""

    def __init__(self) -> None:
        """Initialize an empty callee list."""
        super().__init__()
        self.called: list[str] = []

    def __call__(
        self,
        inp: inputs.SingleInput,
        task: BaseExternalTask[Any, Any],  # noqa: ARG002
        task_db: FieldResolver,  # noqa: ARG002
    ) -> None:
        """Replace TaskInput.resolve_to_task."""
        self.called.append(inp.field)

    def __enter__(self) -> Self:
        """Install mock resolution for SingleInput."""
        super().__enter__()
        self.enter_context(
            mock.patch(
                "debusine.tasks.inputs.SingleInput.resolve_to_task",
                side_effect=self,
                autospec=True,
            )
        )
        return self


class DBFieldResolverTests(TestCase):
    """Test :py:class:`DBFieldResolver`."""

    scenario = scenarios.DefaultContext()
    work_request: ClassVar[WorkRequest]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common data for tests."""
        super().setUpTestData()
        cls.work_request = cls.playground.create_worker_task(
            task_name="noop", workspace=cls.scenario.workspace
        )

    def resolver(self) -> DBFieldResolver:
        """Instantiate the DBFieldResolver to test."""
        task = self.work_request.get_task()
        return DBFieldResolver(task)

    @context.disable_permission_checks()
    def test_lookup_single_artifact(self) -> None:
        """Look up a single artifact."""
        collection = self.playground.create_collection(
            "debian",
            CollectionCategory.ENVIRONMENTS,
            workspace=self.scenario.workspace,
        )
        artifact, _ = self.playground.create_artifact(
            category=ArtifactCategory.SYSTEM_TARBALL,
            data=create_system_tarball_data(
                codename="bookworm", architecture="amd64"
            ),
        )
        collection.manager.add_artifact(
            artifact, user=self.playground.get_default_user()
        )
        task_db = self.resolver()

        lookup = "debian@debian:environments/match:codename=bookworm"
        self.assertEqual(
            task_db.lookup_single_artifact(lookup, label="test"),
            task_db.artifact_as_artifactinfo(
                artifact, label="test", lookup=lookup
            ),
        )

        lookup = "debian/match:codename=bookworm"
        self.assertEqual(
            task_db.lookup_single_artifact(
                lookup,
                default_category=CollectionCategory.ENVIRONMENTS,
                label="test",
            ),
            task_db.artifact_as_artifactinfo(
                artifact, lookup=lookup, label="test"
            ),
        )
        with self.assertRaisesRegex(
            LookupError,
            "'debian' does not specify a category and the context does not "
            "supply a default",
        ):
            task_db.lookup_single_artifact(
                "debian/match:codename=bookworm", label="test"
            )

    def test_lookup_multiple_artifacts(self) -> None:
        collection = self.playground.create_collection(
            "debian",
            CollectionCategory.ENVIRONMENTS,
            workspace=self.scenario.workspace,
        )
        artifacts: list[Artifact] = []
        for codename in "bookworm", "trixie":
            artifact, _ = self.playground.create_artifact(
                category=ArtifactCategory.SYSTEM_TARBALL,
                data=create_system_tarball_data(
                    codename=codename, architecture="amd64"
                ),
            )
            collection.manager.add_artifact(
                artifact, user=self.playground.get_default_user()
            )
            artifacts.append(artifact)
        task_db = self.resolver()

        lookup = LookupMultiple.model_validate(
            {"collection": "debian@debian:environments"}
        )
        result = task_db.lookup_multiple_artifacts(lookup, label="test")
        self.assertCountEqual(
            result.artifacts,
            [
                task_db.artifact_as_basetaskinputartifact(artifact)
                for artifact in artifacts
            ],
        )
        self.assertEqual(result.label, "test")
        self.assertEqual(result.lookup, lookup)

        lookup = LookupMultiple.model_validate({"collection": "debian"})
        result = task_db.lookup_multiple_artifacts(
            lookup,
            default_category=CollectionCategory.ENVIRONMENTS,
            label="test",
        )
        self.assertCountEqual(
            result.artifacts,
            [
                task_db.artifact_as_basetaskinputartifact(artifact)
                for artifact in artifacts
            ],
        )
        self.assertEqual(result.label, "test")
        self.assertEqual(result.lookup, lookup)

        with self.assertRaisesRegex(
            LookupError,
            "'debian' does not specify a category and the context does not "
            "supply a default",
        ):
            task_db.lookup_multiple_artifacts(
                LookupMultiple.model_validate({"collection": "debian"}),
                label="test",
            )

    def test_find_related_artifacts(self) -> None:
        """Find artifacts via relations."""
        upload_artifacts = self.playground.create_upload_artifacts(
            binaries=[("libhello1", "amd64"), ("hello", "all")]
        )
        task_db = self.resolver()
        empty_lookup_multiple = LookupMultiple(cast(tuple[str], []))

        self.assertCountEqual(
            task_db.find_related_artifacts(
                [upload_artifacts.upload.id],
                target_category=ArtifactCategory.SOURCE_PACKAGE,
                label="test",
            ).artifacts,
            [],
        )

        result = task_db.find_related_artifacts(
            [upload_artifacts.upload.id],
            target_category=ArtifactCategory.SOURCE_PACKAGE,
            relation_type=RelationType.EXTENDS,
            label="test",
        )
        self.assertCountEqual(
            result.artifacts,
            [
                task_db.artifact_as_basetaskinputartifact(
                    upload_artifacts.source
                )
            ],
        )
        self.assertEqual(result.lookup, empty_lookup_multiple)
        self.assertEqual(result.label, "test")

        result = task_db.find_related_artifacts(
            [upload_artifacts.upload.id],
            target_category=ArtifactCategory.BINARY_PACKAGE,
            label="test",
        )
        self.assertCountEqual(result.artifacts, [])
        self.assertEqual(result.lookup, empty_lookup_multiple)
        self.assertEqual(result.label, "test")

        result = task_db.find_related_artifacts(
            [upload_artifacts.upload.id],
            target_category=ArtifactCategory.BINARY_PACKAGE,
            relation_type=RelationType.EXTENDS,
            label="test",
        )
        self.assertCountEqual(
            result.artifacts,
            [
                task_db.artifact_as_basetaskinputartifact(artifact)
                for artifact in upload_artifacts.binaries
            ],
        )
        self.assertEqual(result.lookup, empty_lookup_multiple)
        self.assertEqual(result.label, "test")

        self.playground.create_artifact_relation(
            artifact=upload_artifacts.upload,
            target=upload_artifacts.source,
            relation_type=ArtifactRelation.Relations.RELATES_TO,
        )
        result = task_db.find_related_artifacts(
            [upload_artifacts.upload.id],
            target_category=ArtifactCategory.SOURCE_PACKAGE,
            label="test",
        )
        self.assertCountEqual(
            result.artifacts,
            [
                task_db.artifact_as_basetaskinputartifact(
                    upload_artifacts.source
                )
            ],
        )
        self.assertEqual(result.lookup, empty_lookup_multiple)
        self.assertEqual(result.label, "test")

    def test_lookup_single_collection(self) -> None:
        """Look up a single collection."""
        collection = self.playground.create_collection(
            "debian",
            CollectionCategory.ENVIRONMENTS,
            workspace=self.scenario.workspace,
        )
        task_db = self.resolver()

        lookup = "debian@debian:environments"
        self.assertEqual(
            task_db.lookup_single_collection(lookup, label="test"),
            InputCollectionSingle(
                collection_id=collection.id,
                scope_name=self.scenario.workspace.scope.name,
                workspace_name=self.scenario.workspace.name,
                category=collection.category,
                name=collection.name,
                data=collection.data,
                lookup=lookup,
                label="test",
            ),
        )
        self.assertEqual(
            task_db.lookup_single_collection(
                "debian",
                default_category=CollectionCategory.ENVIRONMENTS,
                label="test",
            ),
            InputCollectionSingle(
                collection_id=collection.id,
                scope_name=self.scenario.workspace.scope.name,
                workspace_name=self.scenario.workspace.name,
                category=collection.category,
                name=collection.name,
                data=collection.data,
                lookup="debian",
                label="test",
            ),
        )
        with self.assertRaisesRegex(
            LookupError,
            "'debian' does not specify a category and the context does not "
            "supply a default",
        ):
            task_db.lookup_single_collection("debian", label="test")

    def test_lookup_singleton_collection(self) -> None:
        """Look up a singleton collection."""
        workspace = self.playground.create_workspace(name="test", public=True)
        self.work_request.workspace = workspace
        self.work_request.save()
        collection = self.playground.create_singleton_collection(
            CollectionCategory.PACKAGE_BUILD_LOGS,
            workspace=workspace,
        )
        task_db = self.resolver()

        self.assertEqual(
            task_db.lookup_singleton_collection(
                CollectionCategory.PACKAGE_BUILD_LOGS, label="test"
            ),
            InputCollectionSingle(
                collection_id=collection.id,
                scope_name=workspace.scope.name,
                workspace_name=workspace.name,
                category=collection.category,
                name=collection.name,
                data=collection.data,
                lookup="_@debian:package-build-logs",
                label="test",
            ),
        )
        self.assertIsNone(
            task_db.lookup_singleton_collection(
                CollectionCategory.TASK_HISTORY, label="test"
            )
        )
        self.assertIsNone(
            task_db.lookup_singleton_collection(
                CollectionCategory.ARCHIVE, label="test"
            )
        )

    def test_get_fallback_architecture(self) -> None:
        task_db = self.resolver()
        with mock.patch(
            "debusine.db.models.WorkRequest.get_fallback_architecture",
            return_value=mock.sentinel.arch,
        ):
            self.assertEqual(
                task_db.get_fallback_architecture(), mock.sentinel.arch
            )

    def test_export_suite_signing_keys_none(self) -> None:
        collection = self.playground.create_collection(
            "trixie",
            CollectionCategory.SUITE,
            workspace=self.scenario.workspace,
        )
        task_db = self.resolver()

        self.assertIsNone(task_db.export_suite_signing_keys(collection.id))

    def test_export_suite_signing_keys(self) -> None:
        keys = [
            PGPKey.new(PubKeyAlgorithm.EdDSA, EllipticCurveOID.Ed25519).pubkey
            for _ in range(2)
        ]
        for key in keys:
            self.playground.create_asset_usage(
                resource=self.playground.create_signing_key_asset(
                    purpose=KeyPurpose.OPENPGP_REPOSITORY,
                    fingerprint=key.fingerprint,
                    public_key=str(key),
                    workspace=self.scenario.workspace,
                ),
                workspace=self.scenario.workspace,
            )
        collection = self.playground.create_collection(
            "trixie",
            CollectionCategory.SUITE,
            workspace=self.scenario.workspace,
            data={"signing_keys": [key.fingerprint for key in keys]},
        )
        task_db = self.resolver()

        signing_keys = task_db.export_suite_signing_keys(collection.id)
        assert signing_keys is not None
        self.assertTrue(
            signing_keys.startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----\n")
        )
        self.assertEqual(
            PGPKeyring(signing_keys).fingerprints(),
            {key.fingerprint for key in keys},
        )

    def test_resolve_inputs_default(self) -> None:
        task_db = self.resolver()
        task = mock.MagicMock(spec=BaseExternalTask)
        task.inputs = {
            "all": inputs.SingleInput(field="all"),
            "config": inputs.SingleInput(
                field="config", stage=inputs.Stage.PENDING
            ),
        }
        # Calling without stage runs all tasks
        with MockResolveToTask() as resolve_to_task:
            task_db.resolve_inputs(task)
        self.assertEqual(resolve_to_task.called, ["all", "config"])

    def test_resolve_inputs_partial_stage(self) -> None:
        task_db = self.resolver()
        task = mock.MagicMock(spec=BaseExternalTask)
        task.inputs = {
            "all": inputs.SingleInput(field="all"),
            "config": inputs.SingleInput(
                field="config", stage=inputs.Stage.PENDING
            ),
        }
        # Calling with a stage runs only on the tasks of that stage
        with MockResolveToTask() as resolve_to_task:
            task_db.resolve_inputs(task, stage=inputs.Stage.PENDING)
        self.assertEqual(resolve_to_task.called, ["config"])

    def test_resolve_inputs_all(self) -> None:
        task_db = self.resolver()
        task = mock.MagicMock(spec=BaseExternalTask)
        task.inputs = {
            "all": inputs.SingleInput(field="all"),
            "config": inputs.SingleInput(
                field="config", stage=inputs.Stage.PENDING
            ),
        }
        # Calling with a stage ALL runs all tasks
        with MockResolveToTask() as resolve_to_task:
            task_db.resolve_inputs(task, stage=inputs.Stage.RUNNING)
        self.assertEqual(resolve_to_task.called, ["all", "config"])

    def test_resolve_inputs_multiple_times(self) -> None:
        task_db = self.resolver()
        task = mock.MagicMock(spec=BaseExternalTask)
        task.inputs = {
            "all": inputs.SingleInput(field="all"),
            "config": inputs.SingleInput(
                field="config", stage=inputs.Stage.PENDING
            ),
        }

        with MockResolveToTask() as resolve_to_task:
            task_db.resolve_inputs(task, stage=inputs.Stage.PENDING)
        self.assertEqual(resolve_to_task.called, ["config"])

        # Again re-resolves previously resolved inputs
        with MockResolveToTask() as resolve_to_task:
            task_db.resolve_inputs(task, stage=inputs.Stage.RUNNING)
        self.assertEqual(resolve_to_task.called, ["all", "config"])


class EnvironmentInputTests(TestCase):
    """Test EnvironmentInput and OptionalEnvironmentInput field resolution."""

    def setUp(self) -> None:
        super().setUp()
        # Set up the mock task
        self.task = mock.MagicMock(spec=DBWorkerProxyTask)
        self.task.name = mock.sentinel.task_name
        self.task.data = mock.MagicMock()
        self.task.work_request = mock.MagicMock(spec=WorkRequest)
        self.task.task = mock.MagicMock(spec=BaseTaskWithExecutor)
        self.task.task.name = mock.sentinel.task_name
        self.task.task.backend = mock.sentinel.backend
        # Fields are resolved in order, and this needs to have been already
        # resolved
        self.task.task.build_architecture = mock.sentinel.build_architecture

        # Set up the resolver
        self.resolver = DBFieldResolver(self.task)
        self.resolver_lookup_environment = self.enterContext(
            mock.patch.object(
                self.resolver,
                "lookup_environment",
                return_value=mock.sentinel.environment,
            )
        )

    def setup[F: inputs.DataFieldInput[Any, Any]](self, field: F) -> F:
        """Set up the field to test."""
        field.field = mock.sentinel.field_name
        self.field_get_field = self.enterContext(
            mock.patch.object(
                field, "get_field", return_value=mock.sentinel.lookup
            )
        )
        self.field_check_category = self.enterContext(
            mock.patch.object(field, "check_category")
        )
        return field

    def assertResolves[F](
        self,
        method: Callable[[F], Any],
        field: F,
        *,
        backend: BackendType | None = mock.sentinel.backend,
        image_category: ExecutorImageCategory | None = None,
        try_variant: str | None = mock.sentinel.task_name,
    ) -> None:
        result = method(field)
        self.assertIs(result, mock.sentinel.environment)
        self.field_check_category.assert_called_once_with(
            mock.sentinel.environment
        )
        self.resolver_lookup_environment.assert_called_once_with(
            mock.sentinel.lookup,
            architecture=mock.sentinel.build_architecture,
            backend=backend,
            default_category=CollectionCategory.ENVIRONMENTS,
            image_category=image_category,
            try_variant=try_variant,
            label=mock.sentinel.field_name,
        )

    def test_nonopt_defaults(self) -> None:
        field = self.setup(inputs.EnvironmentInput(field="field"))
        self.assertResolves(self.resolver.resolve_environmentinput, field)

    def test_nonopt_set_backend_false(self) -> None:
        field = self.setup(
            inputs.EnvironmentInput(set_backend=False, field="field")
        )
        self.assertResolves(
            self.resolver.resolve_environmentinput, field, backend=None
        )

    def test_nonopt_try_variant_false(self) -> None:
        field = self.setup(
            inputs.EnvironmentInput(try_variant=False, field="field")
        )
        self.assertResolves(
            self.resolver.resolve_environmentinput, field, try_variant=None
        )

    def test_nonopt_image_category(self) -> None:
        field = self.setup(
            inputs.EnvironmentInput(
                image_category=ExecutorImageCategory.TARBALL, field="field"
            )
        )
        self.assertResolves(
            self.resolver.resolve_environmentinput,
            field,
            image_category=ExecutorImageCategory.TARBALL,
        )

    def test_nonopt_field_is_required(self) -> None:
        field = self.setup(inputs.EnvironmentInput(field="field"))
        self.field_get_field.return_value = None
        with self.assertRaises(AssertionError):
            self.resolver.resolve_environmentinput(field)

    def test_opt_defaults(self) -> None:
        field = self.setup(inputs.OptionalEnvironmentInput(field="field"))
        self.assertResolves(
            self.resolver.resolve_optionalenvironmentinput, field
        )

    def test_opt_missing(self) -> None:
        field = self.setup(inputs.OptionalEnvironmentInput(field="field"))
        self.field_get_field.return_value = None
        self.assertIsNone(self.resolver.resolve_optionalenvironmentinput(field))
        self.field_check_category.assert_not_called()
        self.resolver_lookup_environment.assert_not_called()
