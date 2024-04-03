# Copyright 2024 The Debusine developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the SbuildWorkflow class."""
from django.test import TestCase

from debusine.artifacts import SourcePackage
from debusine.db.models import (
    Artifact,
    WorkRequest,
    WorkflowTemplate,
    default_workspace,
)
from debusine.server.workflows import (
    SbuildWorkflow,
)
from debusine.tasks.models import TaskTypes
from debusine.test import TestHelpersMixin


class SbuildWorkflowTests(TestHelpersMixin, TestCase):
    """Unit tests for SbuildWorkflow class."""

    def test_create_orchestrator(self):
        """Test instantiating a SbuildWorkflow."""
        wr = WorkRequest(
            task_data={
                "input": {
                    "source_artifact_id": 42,
                },
                "environment_id": 1,
                "architectures": ["all", "amd64"],
            }
        )
        w = SbuildWorkflow(wr)
        self.assertEqual(w.data.input.source_artifact_id, 42)
        self.assertEqual(w.data.environment_id, 1)
        self.assertEqual(w.data.architectures, ["all", "amd64"])

    def test_create_work_request(self):
        """Test creating a Sbuild workflow workrequest."""
        directory = self.create_temporary_directory()
        file_dsc = directory / "test_1.0.dsc"
        self.write_dsc_example_file(file_dsc)
        file_tar = directory / "test-1.0.orig.tar.gz"
        file_tar.write_bytes(b"")
        file_debian = directory / "test_1.0.debian.tar.xz"
        file_debian.write_bytes(b"")

        # Create a source package
        source = Artifact.objects.create_from_local_artifact(
            local_artifact=SourcePackage.create(
                name="test",
                version="1.0",
                files=[file_dsc, file_tar, file_debian],
            ),
            workspace=default_workspace(),
        )

        # TODO: create an environment

        template = WorkflowTemplate.objects.create(
            name="test_sbuild",
            workspace=default_workspace(),
            task_name="sbuild",
            task_data={},
        )
        wr = WorkRequest.objects.create_workflow(
            template=template,
            data={
                "input": {
                    "source_artifact_id": source.pk,
                },
                "environment_id": 1,  # TODO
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
                'backend': 'auto',
                'build_components': ['any'],
                'distribution': None,
                'environment_id': 1,
                'host_architecture': 'all',
                'input': {
                    'extra_binary_artifact_ids': [],
                    'source_artifact_id': 1,
                },
            },
        )

        self.assertEqual(children[1].task_type, TaskTypes.WORKER)
        self.assertEqual(children[1].task_name, "sbuild")
        self.assertEqual(
            children[1].task_data,
            {
                'backend': 'auto',
                'build_components': ['any'],
                'distribution': None,
                'environment_id': 1,
                'host_architecture': 'amd64',
                'input': {
                    'extra_binary_artifact_ids': [],
                    'source_artifact_id': 1,
                },
            },
        )
