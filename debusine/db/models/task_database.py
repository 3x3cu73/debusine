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

import itertools
from typing import Any, TYPE_CHECKING, overload

from django.conf import settings

from debusine.artifacts.models import (
    CollectionCategory,
    DebusineTaskConfiguration,
)
from debusine.client.models import (
    LookupChildType,
    model_to_json_serializable_dict,
)
from debusine.db.models.collections import Collection
from debusine.db.models.work_requests import WorkRequest
from debusine.tasks import TaskConfigError
from debusine.tasks.models import LookupMultiple, LookupSingle
from debusine.tasks.server import (
    ArtifactInfo,
    MultipleArtifactInfo,
    TaskDatabaseInterface,
)

if TYPE_CHECKING:
    from debusine.db.models.artifacts import Artifact
    from debusine.tasks import BaseTask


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
        :raises LookupError: if the lookup is invalid in some way.
        """
        # Import here to prevent circular imports
        from debusine.server.collections.lookup import lookup_single

        return (
            None
            if lookup is None
            else self._make_artifact_info(
                lookup_single(
                    lookup=lookup,
                    workspace=self.work_request.workspace,
                    user=self.work_request.created_by,
                    default_category=default_category,
                    workflow_root=self.work_request.get_workflow_root(),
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
        :raises LookupError: if the lookup is invalid in some way.
        """
        # Import here to prevent circular imports
        from debusine.server.collections.lookup import lookup_multiple

        return MultipleArtifactInfo(
            []
            if lookup is None
            else [
                self._make_artifact_info(result.artifact)
                for result in lookup_multiple(
                    lookup=lookup,
                    workspace=self.work_request.workspace,
                    user=self.work_request.created_by,
                    default_category=default_category,
                    workflow_root=self.work_request.get_workflow_root(),
                    expect_type=LookupChildType.ARTIFACT,
                )
            ]
        )

    @overload
    def lookup_single_collection(
        self,
        lookup: LookupSingle,
        default_category: CollectionCategory | None = None,
    ) -> int: ...

    @overload
    def lookup_single_collection(
        self,
        lookup: None,
        default_category: CollectionCategory | None = None,
    ) -> None: ...

    def lookup_single_collection(
        self,
        lookup: LookupSingle | None,
        default_category: CollectionCategory | None = None,
    ) -> int | None:
        """
        Look up a single collection.

        :param lookup: A :ref:`lookup-single`.
        :param default_category: If the first segment of a string lookup
          (which normally identifies a collection) does not specify a
          category, use this as the default category.
        :return: The ID of the collection, or None if the provided lookup is
          None (for convenience in some call sites).
        :raises KeyError: if the lookup does not resolve to an item.
        :raises LookupError: if the lookup is invalid in some way.
        """
        # Import here to prevent circular imports
        from debusine.server.collections.lookup import lookup_single

        return (
            None
            if lookup is None
            else lookup_single(
                lookup=lookup,
                workspace=self.work_request.workspace,
                user=self.work_request.created_by,
                default_category=default_category,
                workflow_root=self.work_request.get_workflow_root(),
                expect_type=LookupChildType.COLLECTION,
            ).collection.id
        )

    def get_server_setting(self, setting: str) -> str:
        """Look up a Django setting (strings only)."""
        value = getattr(settings, setting)
        assert isinstance(value, str)
        return value

    def apply_configuration(
        self,
        task: "BaseTask[Any, Any]",
        subject: str | None,
        context: str | None,
    ) -> tuple[Collection | None, dict[str, Any]]:
        """
        Apply task configuration to a task.

        :param task: the task to configure (unchanged by this function)
        :param subject: subject for configuration lookup
        :param context: configuration context for configuration lookup
        :return: a pair ``(collection|None, dict[str, Any])`` with the
                 collection used to look up configuration, and the resulting
                 configured task data. If no collection is used, the functions
                 returns ``(None, original_task_data)``
        """
        from debusine.server.collections.debusine_task_configuration import (
            build_configuration,
            list_configuration,
        )

        # Import here to prevent circular import
        from debusine.server.collections.lookup import lookup_single

        new_task_data = model_to_json_serializable_dict(
            task.data, exclude_unset=True
        )
        if not (task_configuration := task.data.task_configuration):
            return None, new_task_data

        # Look up the debusine:task-configuration collection
        lookup_result = lookup_single(
            lookup=task_configuration,
            workspace=self.work_request.workspace,
            user=self.work_request.created_by,
            default_category=CollectionCategory.TASK_CONFIGURATION,
            workflow_root=self.work_request.get_workflow_root(),
            expect_type=LookupChildType.COLLECTION,
        )
        config_collection = lookup_result.collection

        # Look up debusine:task-configuration items
        lookup_names = DebusineTaskConfiguration.get_lookup_names(
            task.TASK_TYPE, task.name, subject, context
        )
        config_items = itertools.chain.from_iterable(
            list_configuration(config_collection, name) for name in lookup_names
        )

        # Turn items into a configuration to apply
        default_values, override_values = build_configuration(config_items)

        # Apply default values (add missing values, but also replace explicit
        # None values)
        for k, v in default_values.items():
            if new_task_data.get(k) is None:
                new_task_data[k] = v

        # Apply overrides
        new_task_data.update(override_values)
        return config_collection, new_task_data

    def configure(self, task: "BaseTask[Any, Any]") -> None:
        """Perform server-side task configuration."""
        # Compute dynamic task data once to extract subject and
        # configuration_context
        # TODO: these values can be computed in a separate methods if the rest
        # of compute_dynamic_data becomes too expensive to run twice
        early_dynamic_task_data = task.compute_dynamic_data(self)
        if early_dynamic_task_data is None:
            # TODO: remove this check once compute_dynamic_data is changed to
            # never return None
            self.work_request.dynamic_task_data = None
            self.work_request.save()
            return

        config_collection, configured_task_data = self.apply_configuration(
            task,
            early_dynamic_task_data.subject,
            early_dynamic_task_data.configuration_context,
        )
        self.work_request.configured_task_data = configured_task_data

        try:
            # Ideally we could use self.work_request.get_task
            # However, if a worker was previously assigned we cannot pass it
            # again, losing significant information in BaseTask's attributes.
            # We therefore delegate to BaseTask, which knows how to preserve
            # information set after instantiation.
            configured_task = task.instantiate_with_new_data(
                configured_task_data
            )
        except TaskConfigError as exc:
            exc.add_parent_message("Configured task data is invalid")
            raise

        dynamic_task_data = configured_task.compute_dynamic_data(self)

        # TODO: remove this check once compute_dynamic_data is changed to never
        # return None
        if dynamic_task_data is not None:
            if config_collection is not None:
                dynamic_task_data.task_configuration_id = config_collection.pk
            self.work_request.dynamic_task_data = (
                model_to_json_serializable_dict(
                    dynamic_task_data, exclude_unset=True
                )
            )
        else:
            self.work_request.dynamic_task_data = None

        self.work_request.save()
