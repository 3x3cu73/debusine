# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""
Database interaction for worker tasks on the server.

This TaskDatabase extension is used when Task code is run server-side with
database access.
"""

from collections.abc import Collection as AbcCollection
from typing import Any, TYPE_CHECKING, overload, override

from django.conf import settings

from debusine.artifacts.models import ArtifactCategory, CollectionCategory
from debusine.client.models import LookupChildType, RelationType
from debusine.db.models.artifacts import Artifact
from debusine.db.models.collections import Collection
from debusine.db.models.work_requests import WorkRequest
from debusine.tasks.models import (
    BaseDynamicTaskData,
    LookupMultiple,
    LookupSingle,
)
from debusine.tasks.server import (
    ArtifactInfo,
    CollectionInfo,
    MultipleArtifactInfo,
    TaskDatabaseInterface,
)

if TYPE_CHECKING:
    from debusine.db.models.tasks import DBTask


class TaskDatabase(TaskDatabaseInterface):
    """Implementation of database interaction in worker tasks."""

    def __init__(self, work_request: WorkRequest) -> None:
        """Construct a :py:class:`TaskDatabase`."""
        self.work_request = work_request

    @staticmethod
    def _make_artifact_info(artifact: "Artifact") -> ArtifactInfo:
        """Extract basic information from an artifact."""
        return ArtifactInfo(
            id=artifact.id,
            category=artifact.category,
            data=artifact.create_data(),
        )

    @staticmethod
    def _make_collection_info(collection: "Collection") -> CollectionInfo:
        """Extract basic information from a collection."""
        return CollectionInfo(
            id=collection.id,
            scope_name=collection.workspace.scope.name,
            workspace_name=collection.workspace.name,
            category=collection.category,
            name=collection.name,
            data=collection.data,
        )

    @overload
    def lookup_single_artifact(
        self,
        lookup: LookupSingle,
        default_category: CollectionCategory | None = None,
    ) -> ArtifactInfo: ...

    @overload
    def lookup_single_artifact(
        self,
        lookup: None,
        default_category: CollectionCategory | None = None,
    ) -> None: ...

    def lookup_single_artifact(
        self,
        lookup: LookupSingle | None,
        default_category: CollectionCategory | None = None,
    ) -> ArtifactInfo | None:
        """
        Look up a single artifact.

        :param lookup: A :ref:`lookup-single`.
        :param default_category: If the first segment of a string lookup
          (which normally identifies a collection) does not specify a
          category, use this as the default category.
        :return: Information about the artifact, or None if the provided
          lookup is None (for convenience in some call sites).
        :raises KeyError: if the lookup does not resolve to an item.
        :raises LookupError: if the lookup is invalid in some way, or does
          not resolve to an artifact.
        """
        return (
            None
            if lookup is None
            else self._make_artifact_info(
                self.work_request.lookup_single(
                    lookup=lookup,
                    default_category=default_category,
                    expect_type=LookupChildType.ARTIFACT,
                ).artifact
            )
        )

    def lookup_multiple_artifacts(
        self,
        lookup: LookupMultiple | None,
        default_category: CollectionCategory | None = None,
    ) -> MultipleArtifactInfo:
        """
        Look up multiple artifacts.

        :param lookup: A :ref:`lookup-multiple`.
        :param default_category: If the first segment of a string lookup
          (which normally identifies a collection) does not specify a
          category, use this as the default category.
        :return: Information about each artifact.
        :raises KeyError: if any of the lookups does not resolve to an item.
        :raises LookupError: if any of the lookups is invalid in some way,
          or does not resolve to an artifact.
        """
        return MultipleArtifactInfo(
            []
            if lookup is None
            else [
                self._make_artifact_info(result.artifact)
                for result in self.work_request.lookup_multiple(
                    lookup=lookup,
                    default_category=default_category,
                    expect_type=LookupChildType.ARTIFACT,
                )
            ]
        )

    def find_related_artifacts(
        self,
        artifact_ids: AbcCollection[int],
        target_category: ArtifactCategory,
        relation_type: RelationType = RelationType.RELATES_TO,
    ) -> MultipleArtifactInfo:
        """
        Find artifacts via relations.

        For each of the artifacts in ``artifact_ids``, find all artifacts of
        ``target_category`` that are related to the initial artifacts with a
        relation of type ``relation_type``.

        :param artifact_ids: The IDs of artifacts to start from.
        :param target_category: The category of artifacts to find.
        :param relation_type: The type of relation to follow.
        :return: Information about each artifact.
        """
        return MultipleArtifactInfo(
            [
                self._make_artifact_info(artifact)
                for artifact in Artifact.objects.filter(
                    targeted_by__artifact__in=artifact_ids,
                    category=target_category,
                    targeted_by__type=relation_type,
                )
            ]
        )

    @overload
    def lookup_single_collection(
        self,
        lookup: LookupSingle,
        default_category: CollectionCategory | None = None,
    ) -> CollectionInfo: ...

    @overload
    def lookup_single_collection(
        self,
        lookup: None,
        default_category: CollectionCategory | None = None,
    ) -> None: ...

    @override
    def lookup_single_collection(
        self,
        lookup: LookupSingle | None,
        default_category: CollectionCategory | None = None,
    ) -> CollectionInfo | None:
        return (
            None
            if lookup is None
            else self._make_collection_info(
                self.work_request.lookup_single(
                    lookup=lookup,
                    default_category=default_category,
                    expect_type=LookupChildType.COLLECTION,
                ).collection
            )
        )

    @override
    def get_server_setting(self, setting: str) -> str:
        value = getattr(settings, setting)
        assert isinstance(value, str)
        return value

    @override
    def export_suite_signing_keys(self, suite_id: int) -> str | None:
        # Import here to prevent circular imports
        from debusine.server.collections import DebianSuiteManager

        suite = Collection.objects.get(id=suite_id)
        assert isinstance(suite.manager, DebianSuiteManager)
        return suite.manager.export_signing_keys()

    def compute_system_provided_tags(self) -> set[str]:
        """Compute the system set of task-provided tags."""
        # Prevent circular import
        import debusine.tasks.tags as ttags

        ws = self.work_request.workspace

        provided_tags: set[str] = set()
        provided_tags.add(ttags.SCOPE_PREFIX + ws.scope.name)
        provided_tags.add(ttags.WORKSPACE_PREFIX + f"{ws.scope.name}:{ws.name}")

        for group in self.work_request.created_by.debusine_groups.values(
            "scope__name", "workspace__name", "name"
        ):
            provided_tags.add(
                ttags.GROUP_PREFIX
                + group["scope__name"]
                + ":"
                + (group["workspace__name"] or "")
                + ":"
                + group["name"]
            )

        return provided_tags

    def compute_user_provided_tags(
        self, dynamic_data: BaseDynamicTaskData
    ) -> set[str]:
        """Compute the user set of task-provided tags."""
        # Prevent circular import
        import debusine.tasks.tags as ttags

        provided_tags: set[str] = set()
        if package_name := dynamic_data.get_source_package_name():
            provided_tags.add(ttags.SOURCE_PACKAGE_PREFIX + package_name)
        return provided_tags

    def apply_task_configuration(
        self,
        task: "DBTask[Any, Any]",
        config_collection: Collection | None,
    ) -> None:
        """
        Apply task configuration to this task and work request.

        This is not part of TaskDatabaseInterface, as it is only used
        Django-side.
        """
        import debusine.server.tags as tags
        import debusine.tasks.tags as ttags
        import debusine.worker.tags as wtags
        from debusine.server.collections.debusine_task_configuration import (
            apply_configuration,
        )

        # Compute the configured task data
        self.work_request.configured_task_data = task.data.model_dump(
            mode="json", exclude_unset=True
        )

        # Compute dynamic task data once to extract subject and
        # configuration_context
        # TODO: these values can be computed in a separate methods if the rest
        # TODO: of compute_dynamic_data becomes too expensive to run twice
        # TODO: this may be replaced with using tags computed as system tags
        early_dynamic_task_data = task.compute_dynamic_data(self)

        if config_collection is not None:
            apply_configuration(
                self.work_request.configured_task_data,
                config_collection,
                task.TASK_TYPE,
                task.name,
                early_dynamic_task_data.subject,
                early_dynamic_task_data.configuration_context,
            )

        # Build the set of task-provided tags
        tagset = tags.make_task_provided_tagset()
        tagset.add(ttags.PROVENANCE_SYSTEM, self.compute_system_provided_tags())
        tagset.add(
            ttags.PROVENANCE_USER,
            self.compute_user_provided_tags(early_dynamic_task_data),
        )
        tagset.finalize()
        self.work_request.scheduler_tags_provided = sorted(tagset.tags)
        del tagset

        # Build the set of task-required tags
        tagset = tags.make_task_required_tagset()
        tagset.add(wtags.PROVENANCE_SYSTEM, task.compute_system_required_tags())
        tagset.finalize()
        self.work_request.scheduler_tags_required = sorted(tagset.tags)
