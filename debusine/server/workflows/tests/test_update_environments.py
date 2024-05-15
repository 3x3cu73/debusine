# Copyright 2024 The Debusine developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for UpdateEnvironmentsWorkflow."""

from typing import Any

from django.test import TestCase

from debusine.db.models import WorkRequest, WorkflowTemplate, default_workspace
from debusine.server.collections.tests.utils import CollectionTestMixin
from debusine.server.scheduler import schedule
from debusine.server.workflows import UpdateEnvironmentsWorkflow
from debusine.tasks.models import TaskTypes


class UpdateEnvironmentsWorkflowTests(CollectionTestMixin, TestCase):
    """Unit tests for UpdateEnvironmentsWorkflow."""

    def create_update_environments_template(
        self,
        name: str = "update_environments",
        task_data: dict[str, Any] | None = None,
    ) -> WorkflowTemplate:
        """Create an update_environments WorkflowTemplate."""
        return WorkflowTemplate.objects.create(
            name=name,
            workspace=default_workspace(),
            task_name="update_environments",
            task_data=task_data or {},
        )

    def test_create_orchestrator(self):
        """Instantiate an UpdateEnvironmentsWorkflow."""
        wr = WorkRequest(
            task_data={
                "vendor": "debian",
                "targets": [
                    {
                        "codename": "bookworm",
                        "architectures": ["amd64"],
                        "mmdebstrap_template": {},
                    }
                ],
            },
            workspace=default_workspace(),
        )
        w = UpdateEnvironmentsWorkflow(wr)
        self.assertEqual(w.data.vendor, "debian")
        self.assertEqual(len(w.data.targets), 1)
        self.assertEqual(w.data.targets[0].codename, "bookworm")
        self.assertEqual(w.data.targets[0].architectures, ["amd64"])
        self.assertEqual(w.data.targets[0].mmdebstrap_template, {})

    def test_create_work_requests(self):
        """Create specified work requests."""
        template = self.create_update_environments_template(
            task_data={
                "vendor": "debian",
                "targets": [
                    {
                        "codename": "bookworm",
                        "architectures": ["amd64"],
                        "mmdebstrap_template": {
                            "bootstrap_repositories": [
                                {"mirror": "https://deb.debian.org/debian"}
                            ]
                        },
                    },
                    {
                        "codename": "trixie",
                        "variant": "autopkgtest",
                        "architectures": ["amd64", "arm64"],
                        "simplesystemimagebuild_template": {
                            "bootstrap_options": {"variant": "minbase"},
                            "bootstrap_repositories": [
                                {"mirror": "https://deb.debian.org/debian"}
                            ],
                            "disk_image": {
                                "format": "qcow2",
                                "partitions": [
                                    {"size": 2, "filesystem": "ext4"}
                                ],
                            },
                        },
                    },
                ],
            }
        )
        wr = WorkRequest.objects.create_workflow(
            template=template, data={}, created_by=self.get_test_user()
        )
        self.assertEqual(wr.status, WorkRequest.Statuses.PENDING)
        self.assertEqual(schedule(), [wr])

        children = list(WorkRequest.objects.filter(parent=wr).order_by("id"))
        self.assertEqual(len(children), 2)

        self.assertEqual(children[0].status, WorkRequest.Statuses.BLOCKED)
        self.assertEqual(children[0].task_type, TaskTypes.INTERNAL)
        self.assertEqual(children[0].task_name, "synchronization_point")
        self.assertQuerysetEqual(children[0].dependencies.all(), [wr])
        self.assertEqual(
            children[0].workflow_data_json,
            {"display_name": "bookworm", "step": "bookworm"},
        )
        bookworm_children = list(
            WorkRequest.objects.filter(parent=children[0]).order_by("id")
        )
        self.assertEqual(len(bookworm_children), 1)
        expected_bookworm_task_data = {
            "bootstrap_repositories": [
                {"mirror": "https://deb.debian.org/debian", "suite": "bookworm"}
            ],
        }
        expected_bookworm_reaction = {
            "action": "update-collection-with-artifacts",
            "artifact_filters": {"category": "debian:system-tarball"},
            "collection": "debian@debian:environments",
            "name_template": None,
            "variables": {"codename": "bookworm"},
        }

        self.assertEqual(
            bookworm_children[0].status, WorkRequest.Statuses.BLOCKED
        )
        self.assertEqual(bookworm_children[0].task_type, TaskTypes.WORKER)
        self.assertEqual(bookworm_children[0].task_name, "mmdebstrap")
        self.assertEqual(
            bookworm_children[0].task_data,
            {
                "bootstrap_options": {"architecture": "amd64"},
                **expected_bookworm_task_data,
            },
        )
        self.assertQuerysetEqual(
            bookworm_children[0].dependencies.all(), [children[0]]
        )
        self.assertEqual(
            bookworm_children[0].workflow_data_json,
            {
                "display_name": "Build tarball for bookworm/amd64",
                "step": "mmdebstrap-bookworm-amd64",
            },
        )
        self.assertEqual(
            bookworm_children[0].event_reactions_json,
            {"on_failure": [], "on_success": [expected_bookworm_reaction]},
        )

        self.assertEqual(children[1].status, WorkRequest.Statuses.BLOCKED)
        self.assertEqual(children[1].task_type, TaskTypes.INTERNAL)
        self.assertEqual(children[1].task_name, "synchronization_point")
        self.assertQuerysetEqual(children[1].dependencies.all(), [wr])
        self.assertEqual(
            children[1].workflow_data_json,
            {
                "display_name": "trixie-autopkgtest",
                "step": "trixie-autopkgtest",
            },
        )
        trixie_children = list(
            WorkRequest.objects.filter(parent=children[1]).order_by("id")
        )
        self.assertEqual(len(trixie_children), 2)
        expected_trixie_task_data = {
            "bootstrap_repositories": [
                {
                    "mirror": "https://deb.debian.org/debian",
                    "suite": "trixie",
                }
            ],
            "disk_image": {
                "format": "qcow2",
                "partitions": [{"size": 2, "filesystem": "ext4"}],
            },
        }
        expected_trixie_reaction = {
            "action": "update-collection-with-artifacts",
            "artifact_filters": {"category": "debian:system-image"},
            "collection": "debian@debian:environments",
            "name_template": None,
            "variables": {"codename": "trixie", "variant": "autopkgtest"},
        }

        self.assertEqual(
            trixie_children[0].status, WorkRequest.Statuses.BLOCKED
        )
        self.assertEqual(trixie_children[0].task_type, TaskTypes.WORKER)
        self.assertEqual(trixie_children[0].task_name, "simplesystemimagebuild")
        self.assertEqual(
            trixie_children[0].task_data,
            {
                "bootstrap_options": {
                    "architecture": "amd64",
                    "variant": "minbase",
                },
                **expected_trixie_task_data,
            },
        )
        self.assertQuerysetEqual(
            trixie_children[0].dependencies.all(), [children[1]]
        )
        self.assertEqual(
            trixie_children[0].workflow_data_json,
            {
                "display_name": "Build image for trixie/amd64 (autopkgtest)",
                "step": "simplesystemimagebuild-trixie-amd64-autopkgtest",
            },
        )
        self.assertEqual(
            trixie_children[0].event_reactions_json,
            {"on_failure": [], "on_success": [expected_trixie_reaction]},
        )

        self.assertEqual(
            trixie_children[1].status, WorkRequest.Statuses.BLOCKED
        )
        self.assertEqual(trixie_children[1].task_type, TaskTypes.WORKER)
        self.assertEqual(trixie_children[1].task_name, "simplesystemimagebuild")
        self.assertEqual(
            trixie_children[1].task_data,
            {
                "bootstrap_options": {
                    "architecture": "arm64",
                    "variant": "minbase",
                },
                **expected_trixie_task_data,
            },
        )
        self.assertQuerysetEqual(
            trixie_children[1].dependencies.all(), [children[1]]
        )
        self.assertEqual(
            trixie_children[1].workflow_data_json,
            {
                "display_name": "Build image for trixie/arm64 (autopkgtest)",
                "step": "simplesystemimagebuild-trixie-arm64-autopkgtest",
            },
        )
        self.assertEqual(
            trixie_children[1].event_reactions_json,
            {"on_failure": [], "on_success": [expected_trixie_reaction]},
        )

        # populate() is idempotent.
        orchestrator = UpdateEnvironmentsWorkflow(wr)
        orchestrator.populate()
        children = list(WorkRequest.objects.filter(parent=wr).order_by("id"))
        self.assertEqual(len(children), 2)
        self.assertEqual(
            WorkRequest.objects.filter(parent=children[0]).count(), 1
        )
        self.assertEqual(
            WorkRequest.objects.filter(parent=children[1]).count(), 2
        )

    def test_event_reaction(self):
        """The event reaction created by the workflow can be handled."""
        template = self.create_update_environments_template(
            task_data={
                "vendor": "debian",
                "targets": [
                    {
                        "codename": "bookworm",
                        "architectures": ["amd64"],
                        "mmdebstrap_template": {
                            "bootstrap_repositories": [
                                {"mirror": "https://deb.debian.org/debian"}
                            ]
                        },
                    }
                ],
            }
        )
        wr = WorkRequest.objects.create_workflow(
            template=template, data={}, created_by=self.get_test_user()
        )
        self.assertEqual(schedule(), [wr])
        child = WorkRequest.objects.get(parent__parent=wr)
        child.status = WorkRequest.Statuses.PENDING
        collection = self.create_collection(
            name="debian", category="debian:environments"
        )
        tarball, _ = self.create_artifact(
            category="debian:system-tarball",
            data={"architecture": "amd64"},
            work_request=child,
        )

        child.mark_completed(WorkRequest.Results.SUCCESS)

        self.assertEqual(
            collection.manager.lookup(
                "match:format=tarball:codename=bookworm:architecture=amd64"
            ).artifact,
            tarball,
        )
