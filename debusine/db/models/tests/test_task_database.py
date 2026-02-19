# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for database interaction for worker tasks on the server."""

from typing import ClassVar
from unittest import mock

from pgpy import PGPKey, PGPKeyring
from pgpy.constants import EllipticCurveOID, PubKeyAlgorithm

import debusine.tasks.tags as ttags
import debusine.worker.tags as wtags
from debusine.artifacts.models import ArtifactCategory, CollectionCategory
from debusine.assets.models import KeyPurpose
from debusine.client.models import RelationType
from debusine.db.context import context
from debusine.db.models import (
    Artifact,
    ArtifactRelation,
    TaskDatabase,
    WorkRequest,
)
from debusine.db.playground import scenarios
from debusine.tasks.models import LookupMultiple
from debusine.tasks.server import ArtifactInfo, CollectionInfo
from debusine.test.django import TestCase
from debusine.test.test_utils import create_system_tarball_data


class TaskDatabaseTests(TestCase):
    """Test database interaction in worker tasks."""

    scenario = scenarios.DefaultContext()
    work_request: ClassVar[WorkRequest]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common data for tests."""
        super().setUpTestData()
        cls.work_request = cls.playground.create_worker_task(
            task_name="noop", workspace=cls.scenario.workspace
        )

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
        task_db = TaskDatabase(self.work_request)

        self.assertEqual(
            task_db.lookup_single_artifact(
                "debian@debian:environments/match:codename=bookworm"
            ),
            ArtifactInfo(
                id=artifact.id,
                category=artifact.category,
                data=artifact.create_data(),
            ),
        )
        self.assertEqual(
            task_db.lookup_single_artifact(
                "debian/match:codename=bookworm",
                default_category=CollectionCategory.ENVIRONMENTS,
            ),
            ArtifactInfo(
                id=artifact.id,
                category=artifact.category,
                data=artifact.create_data(),
            ),
        )
        with self.assertRaisesRegex(
            LookupError,
            "'debian' does not specify a category and the context does not "
            "supply a default",
        ):
            task_db.lookup_single_artifact("debian/match:codename=bookworm")

    def test_lookup_multiple_artifacts(self) -> None:
        """Look up multiple artifacts."""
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
        task_db = TaskDatabase(self.work_request)

        self.assertCountEqual(
            task_db.lookup_multiple_artifacts(
                LookupMultiple.model_validate(
                    {"collection": "debian@debian:environments"}
                )
            ),
            [
                ArtifactInfo(
                    id=artifact.id,
                    category=artifact.category,
                    data=artifact.create_data(),
                )
                for artifact in artifacts
            ],
        )
        self.assertCountEqual(
            task_db.lookup_multiple_artifacts(
                LookupMultiple.model_validate({"collection": "debian"}),
                default_category=CollectionCategory.ENVIRONMENTS,
            ),
            [
                ArtifactInfo(
                    id=artifact.id,
                    category=artifact.category,
                    data=artifact.create_data(),
                )
                for artifact in artifacts
            ],
        )
        with self.assertRaisesRegex(
            LookupError,
            "'debian' does not specify a category and the context does not "
            "supply a default",
        ):
            task_db.lookup_multiple_artifacts(
                LookupMultiple.model_validate({"collection": "debian"})
            )

    def test_find_related_artifacts(self) -> None:
        """Find artifacts via relations."""
        upload_artifacts = self.playground.create_upload_artifacts(
            binaries=[("libhello1", "amd64"), ("hello", "all")]
        )
        task_db = TaskDatabase(self.work_request)

        self.assertCountEqual(
            task_db.find_related_artifacts(
                [upload_artifacts.upload.id], ArtifactCategory.SOURCE_PACKAGE
            ),
            [],
        )
        self.assertCountEqual(
            task_db.find_related_artifacts(
                [upload_artifacts.upload.id],
                ArtifactCategory.SOURCE_PACKAGE,
                relation_type=RelationType.EXTENDS,
            ),
            [
                ArtifactInfo(
                    id=upload_artifacts.source.id,
                    category=upload_artifacts.source.category,
                    data=upload_artifacts.source.create_data(),
                )
            ],
        )
        self.assertCountEqual(
            task_db.find_related_artifacts(
                [upload_artifacts.upload.id], ArtifactCategory.BINARY_PACKAGE
            ),
            [],
        )
        self.assertCountEqual(
            task_db.find_related_artifacts(
                [upload_artifacts.upload.id],
                ArtifactCategory.BINARY_PACKAGE,
                relation_type=RelationType.EXTENDS,
            ),
            [
                ArtifactInfo(
                    id=artifact.id,
                    category=artifact.category,
                    data=artifact.create_data(),
                )
                for artifact in upload_artifacts.binaries
            ],
        )

        self.playground.create_artifact_relation(
            artifact=upload_artifacts.upload,
            target=upload_artifacts.source,
            relation_type=ArtifactRelation.Relations.RELATES_TO,
        )
        self.assertCountEqual(
            task_db.find_related_artifacts(
                [upload_artifacts.upload.id], ArtifactCategory.SOURCE_PACKAGE
            ),
            [
                ArtifactInfo(
                    id=upload_artifacts.source.id,
                    category=upload_artifacts.source.category,
                    data=upload_artifacts.source.create_data(),
                )
            ],
        )

    def test_lookup_single_collection(self) -> None:
        """Look up a single collection."""
        collection = self.playground.create_collection(
            "debian",
            CollectionCategory.ENVIRONMENTS,
            workspace=self.scenario.workspace,
        )
        task_db = TaskDatabase(self.work_request)

        self.assertEqual(
            task_db.lookup_single_collection("debian@debian:environments"),
            CollectionInfo(
                id=collection.id,
                scope_name=self.scenario.workspace.scope.name,
                workspace_name=self.scenario.workspace.name,
                category=collection.category,
                name=collection.name,
                data=collection.data,
            ),
        )
        self.assertEqual(
            task_db.lookup_single_collection(
                "debian",
                default_category=CollectionCategory.ENVIRONMENTS,
            ),
            CollectionInfo(
                id=collection.id,
                scope_name=self.scenario.workspace.scope.name,
                workspace_name=self.scenario.workspace.name,
                category=collection.category,
                name=collection.name,
                data=collection.data,
            ),
        )
        with self.assertRaisesRegex(
            LookupError,
            "'debian' does not specify a category and the context does not "
            "supply a default",
        ):
            task_db.lookup_single_collection("debian")

    def test_lookup_singleton_collection(self) -> None:
        """Look up a singleton collection."""
        workspace = self.playground.create_workspace(name="test", public=True)
        self.work_request.workspace = workspace
        self.work_request.save()
        collection = self.playground.create_singleton_collection(
            CollectionCategory.PACKAGE_BUILD_LOGS,
            workspace=workspace,
        )
        task_db = TaskDatabase(self.work_request)

        self.assertEqual(
            task_db.lookup_singleton_collection(
                CollectionCategory.PACKAGE_BUILD_LOGS
            ),
            CollectionInfo(
                id=collection.id,
                scope_name=workspace.scope.name,
                workspace_name=workspace.name,
                category=collection.category,
                name=collection.name,
                data=collection.data,
            ),
        )
        self.assertIsNone(
            task_db.lookup_singleton_collection(CollectionCategory.TASK_HISTORY)
        )
        self.assertIsNone(
            task_db.lookup_singleton_collection(CollectionCategory.ARCHIVE)
        )

    def test_export_suite_signing_keys_none(self) -> None:
        collection = self.playground.create_collection(
            "trixie",
            CollectionCategory.SUITE,
            workspace=self.scenario.workspace,
        )
        task_db = TaskDatabase(self.work_request)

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
        task_db = TaskDatabase(self.work_request)

        signing_keys = task_db.export_suite_signing_keys(collection.id)
        assert signing_keys is not None
        self.assertTrue(
            signing_keys.startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----\n")
        )
        self.assertEqual(
            PGPKeyring(signing_keys).fingerprints(),
            {key.fingerprint for key in keys},
        )

    def test_compute_system_provided_tags(self) -> None:
        self.playground.create_group("test", [self.scenario.user])
        self.playground.create_group(
            "test", [self.scenario.user], workspace=self.scenario.workspace
        )
        task_db = TaskDatabase(self.work_request)
        ws = self.scenario.workspace
        self.assertCountEqual(
            task_db.compute_system_provided_tags(),
            [
                ttags.SCOPE_PREFIX + ws.scope.name,
                ttags.WORKSPACE_PREFIX + f"{ws.scope.name}:{ws.name}",
                ttags.GROUP_PREFIX + f"{ws.scope.name}::test",
                ttags.GROUP_PREFIX + f"{ws.scope.name}:{ws.name}:test",
            ],
        )

    def test_compute_user_provided_tags_no_source_package_name(self) -> None:
        task_db = TaskDatabase(self.work_request)
        early_dynamic_task_data = mock.Mock()
        early_dynamic_task_data.get_source_package_name = mock.Mock(
            return_value=None
        )
        tags = task_db.compute_user_provided_tags(early_dynamic_task_data)
        self.assertCountEqual(tags, [])

    def test_compute_user_provided_tags_with_source_package_name(self) -> None:
        task_db = TaskDatabase(self.work_request)
        early_dynamic_task_data = mock.Mock()
        early_dynamic_task_data.get_source_package_name = mock.Mock(
            return_value="foo"
        )
        tags = task_db.compute_user_provided_tags(early_dynamic_task_data)
        self.assertCountEqual(tags, [ttags.SOURCE_PACKAGE_PREFIX + "foo"])

    def test_compute_tagsets(self) -> None:
        task = self.work_request.get_task()
        task_db = TaskDatabase(self.work_request)

        for (
            provided,
            required,
            expected_provided,
            expected_required,
        ) in (
            ({}, {}, [], []),
            (
                {
                    "system": {
                        ttags.GROUP_PREFIX + "group",
                        ttags.SCOPE_PREFIX + "scope",
                        ttags.WORKSPACE_PREFIX + "scope:workspace",
                    },
                },
                {"system": {wtags.CAP_PREFIX + "test"}},
                [
                    ttags.GROUP_PREFIX + "group",
                    ttags.SCOPE_PREFIX + "scope",
                    ttags.WORKSPACE_PREFIX + "scope:workspace",
                ],
                [wtags.CAP_PREFIX + "test"],
            ),
            (
                {
                    "system": {ttags.SOURCE_PACKAGE_PREFIX + "test"},
                    "user": {
                        ttags.GROUP_PREFIX + "group",
                        ttags.SCOPE_PREFIX + "scope",
                        ttags.WORKSPACE_PREFIX + "scope:workspace",
                    },
                },
                {},
                [ttags.SOURCE_PACKAGE_PREFIX + "test"],
                [],
            ),
            (
                {"system": {"a", "c", "b"}, "user": {"d", "c", "e"}},
                {"system": {"f", "e", "d"}},
                ["a", "b", "c", "d", "e"],
                ["d", "e", "f"],
            ),
        ):
            with (
                self.subTest(
                    system_provided=str(provided),
                    system_required=str(required),
                ),
                mock.patch.object(
                    task_db,
                    "compute_system_provided_tags",
                    return_value=provided.get("system", set()),
                ),
                mock.patch.object(
                    task_db,
                    "compute_user_provided_tags",
                    return_value=provided.get("user", set()),
                ),
                mock.patch.object(
                    task,
                    "compute_system_required_tags",
                    return_value=required.get("system", set()),
                ),
            ):
                task_db.apply_task_configuration(task, None)
                self.assertEqual(
                    self.work_request.scheduler_tags_provided, expected_provided
                )
                self.assertEqual(
                    self.work_request.scheduler_tags_required, expected_required
                )
