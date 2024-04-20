# Copyright 2024 The Debusine developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the SbuildWorkflow class."""
from typing import Any, cast

from django.test import TestCase

from debusine.db.models import (
    WorkRequest,
    WorkflowTemplate,
    default_workspace,
)
from debusine.server.collections import DebianEnvironmentsManager
from debusine.server.collections.tests.utils import CollectionTestMixin
from debusine.server.workflows import (
    SbuildWorkflow,
)
from debusine.tasks.models import BackendType, TaskTypes


class SbuildWorkflowTests(CollectionTestMixin, TestCase):
    """Unit tests for SbuildWorkflow class."""

    def create_sbuild_template(
        self, name: str = "sbuild", task_data: dict[str, Any] | None = None
    ):
        """Create a sbuild WorkflowTemplate."""
        return WorkflowTemplate.objects.create(
            name=name,
            workspace=default_workspace(),
            task_name="sbuild",
            task_data=task_data or {},
        )

    def test_create_orchestrator(self):
        """Test instantiating a SbuildWorkflow."""
        wr = WorkRequest(
            task_data={
                "input": {
                    "source_artifact_id": 42,
                },
                "target_distribution": "Debian:bookworm",
                "architectures": ["all", "amd64"],
            },
            workspace=default_workspace(),
        )
        w = SbuildWorkflow(wr)
        self.assertEqual(w.data.input.source_artifact_id, 42)
        self.assertEqual(w.data.target_distribution, "Debian:bookworm")
        self.assertEqual(w.data.backend, BackendType.AUTO)
        self.assertEqual(w.data.architectures, ["all", "amd64"])

    def test_validate_input(self):
        """Test that validate_input passes a valid case."""
        user = self.get_test_user()

        environments = self.create_debian_environments_collection()
        environments_manager = cast(
            DebianEnvironmentsManager, environments.manager
        )

        data = {
            "codename": "bookworm",
            "architecture": "amd64",
            "variant": "apt",
        }
        tarball, _ = self.create_artifact(
            category="debian:system-tarball",
            data={**data, "with_dev": True},
        )

        tarball_item = environments_manager.add_artifact(tarball, user=user)

        source = self.create_source_package(
            "hello", "1.0", dsc_fields={"Architecture": "all"}
        )

        template = self.create_sbuild_template()
        wr = WorkRequest.objects.create_workflow(
            template=template,
            data={
                "input": {
                    "source_artifact_id": source.pk,
                },
                "target_distribution": "Debian:bookworm",
                "architectures": ["all", "amd64"],
            },
            created_by=user,
        )
        self.assertEqual(wr.status, WorkRequest.Statuses.BLOCKED)

        w = SbuildWorkflow(wr)
        self.assertEqual(w.source_package, source)
        self.assertEqual(w.architectures, {"all"})
        self.assertEqual(w.environments_manager, environments_manager)
        self.assertEqual(w.environment_type, "tarball")
        self.assertEqual(w._get_environment("amd64"), tarball_item)
        w.validate_input()

    #  * ``input`` (required): see :ref:`package-build-task`
    #  * ``target_distribution`` (required string):
    #    ``vendor:codename`` to specify the environment to use for
    #    building. It will be used to determine ``distribution`` or
    #    ``environment_id``, depending on ``backend``.
    #  * ``backend`` (optional string): see :ref:`package-build-task`
    #  * ``architectures`` (required list of strings): list of architectures to
    #    build. It can include ``all`` to build a binary for
    #    ``Architecture: all``

    def test_create_work_request(self):
        """Test creating a Sbuild workflow workrequest."""
        # Create a source package
        source = self.create_source_package(
            "hello", "1.0", dsc_fields={"Architecture": "all amd64"}
        )

        template = self.create_sbuild_template()
        wr = WorkRequest.objects.create_workflow(
            template=template,
            data={
                "input": {
                    "source_artifact_id": source.pk,
                },
                "backend": "schroot",
                "target_distribution": "Debian:bookworm",
                "architectures": ["all", "amd64"],
            },
            created_by=self.get_test_user(),
        )
        self.assertEqual(wr.status, WorkRequest.Statuses.BLOCKED)

        children = list(WorkRequest.objects.filter(parent=wr))
        self.assertEqual(len(children), 2)

        self.assertEqual(children[0].task_type, TaskTypes.WORKER)
        self.assertEqual(children[0].task_name, "sbuild")
        self.assertEqual(
            children[0].task_data,
            {
                'backend': 'schroot',
                'build_components': ['any'],
                'distribution': "bookworm",
                'environment': None,
                'host_architecture': 'all',
                'input': {
                    'extra_binary_artifact_ids': [],
                    'source_artifact_id': source.pk,
                },
            },
        )
        self.assertEqual(
            children[0].workflow_data_json,
            {
                'allow_failure': False,
                'display_name': "Build all",
                'step': "build-all",
            },
        )

        self.assertEqual(children[1].task_type, TaskTypes.WORKER)
        self.assertEqual(children[1].task_name, "sbuild")
        self.assertEqual(
            children[1].task_data,
            {
                'backend': 'schroot',
                'build_components': ['any'],
                'distribution': "bookworm",
                'environment': None,
                'host_architecture': 'amd64',
                'input': {
                    'extra_binary_artifact_ids': [],
                    'source_artifact_id': source.pk,
                },
            },
        )
        self.assertEqual(
            children[1].workflow_data_json,
            {
                'allow_failure': False,
                'display_name': "Build amd64",
                'step': "build-amd64",
            },
        )
