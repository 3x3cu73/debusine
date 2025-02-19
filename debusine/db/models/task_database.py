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
from collections.abc import Generator, Iterable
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
from debusine.db.models.collections import Collection, CollectionItem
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

    @staticmethod
    def _lookup_config_by_name(
        config_collection: "Collection", name: str
    ) -> DebusineTaskConfiguration | None:
        """Lookup a DebusineTaskConfiguration object by name."""
        try:
            item = config_collection.child_items.get(
                name=name, child_type=CollectionItem.Types.BARE
            )
        except CollectionItem.DoesNotExist:
            return None

        try:
            return DebusineTaskConfiguration(**item.data)
        except ValueError as exc:
            raise TaskConfigError(
                "debusine:task-configuration item does not validate", exc
            )

    @classmethod
    def _lookup_templates(
        cls,
        config_collection: "Collection",
        entry: DebusineTaskConfiguration,
        stack: tuple[str, ...] = (),
    ) -> Generator[DebusineTaskConfiguration, None, None]:
        """
        Generate Task Configuration objects for a list of template names.

        :param config_collection: collection to use for lookups
        :param entry: entry with the list of template names to lookup
        :param stack: template names we are currently resolving, used to detect
                      circular loops
        """
        for name in entry.use_templates:
            if name in stack:
                raise TaskConfigError(
                    f"{entry.name()}: template lookup cycle detected: "
                    + "→".join(stack + (name,))
                )
            if (
                template_entry := cls._lookup_config_by_name(
                    config_collection, f"template:{name}"
                )
            ) is None:
                raise TaskConfigError(
                    f"{entry.name()} references missing template {name!r}"
                )
            if template_entry.use_templates:
                yield from cls._lookup_templates(
                    config_collection, template_entry, stack + (name,)
                )
            yield template_entry

    @classmethod
    def _list_configuration(
        cls, config_collection: "Collection", name: str
    ) -> Generator[DebusineTaskConfiguration, None, None]:
        """
        Lookup DebusineTaskConfiguration objects for an item name.

        The resulting sequence also contains referenced template elements.
        """
        if (
            entry := cls._lookup_config_by_name(config_collection, name)
        ) is None:
            return

        # Look up referenced templates
        yield from cls._lookup_templates(config_collection, entry)

        yield entry

    @staticmethod
    def _build_configuration(
        items: Iterable[DebusineTaskConfiguration],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Turn config items into configuration to apply to task data."""
        default_values: dict[str, Any] = {}
        override_values: dict[str, Any] = {}
        locked_values = set()

        for config_item in items:
            # Drop all the entries referenced in `delete_values` (except
            # locked values)
            for key in config_item.delete_values:
                if key in locked_values:
                    continue
                default_values.pop(key, None)
                override_values.pop(key, None)

            # Merge the default/override values in the response
            # (except locked values)
            for key, value in config_item.default_values.items():
                if key in locked_values:
                    continue
                default_values[key] = value
            for key, value in config_item.override_values.items():
                if key in locked_values:
                    continue
                override_values[key] = value

            # Update the set of locked values
            locked_values.update(config_item.lock_values)

        return default_values, override_values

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
            self._list_configuration(config_collection, name)
            for name in lookup_names
        )

        # Turn items into a configuration to apply
        default_values, override_values = self._build_configuration(
            config_items
        )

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
