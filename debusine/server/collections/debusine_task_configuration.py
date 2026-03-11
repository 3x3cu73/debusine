# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""The collection manager for debusine:task-configuration collections."""

import datetime as dt
import itertools
from collections.abc import Collection as ABCCollection
from collections.abc import Generator, Iterable
from typing import Any, NamedTuple

from django.db import IntegrityError
from django.db.models import JSONField, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from debusine.artifacts.models import (
    BareDataCategory,
    CollectionCategory,
    DebusineTaskConfiguration,
)
from debusine.db.models import Collection, CollectionItem, User, WorkRequest
from debusine.db.tasks import DBTask
from debusine.server.collections.base import (
    CollectionManagerInterface,
    ItemAdditionError,
)
from debusine.server.tags import (
    make_task_provided_tagset,
    make_task_required_tagset,
)
from debusine.tasks import TaskConfigError


class DebusineTaskConfigurationManager(CollectionManagerInterface):
    """Manage collection of category debusine:task-configuration."""

    COLLECTION_CATEGORY = CollectionCategory.TASK_CONFIGURATION
    VALID_BARE_DATA_CATEGORIES = frozenset(
        {BareDataCategory.TASK_CONFIGURATION}
    )

    def do_add_bare_data(
        self,
        category: BareDataCategory,
        *,
        user: User,
        workflow: WorkRequest | None = None,
        data: dict[str, Any] | None = None,
        name: str | None = None,  # noqa: U100
        replace: bool = False,
        created_at: dt.datetime | None = None,
        replaced_by: CollectionItem | None = None,
    ) -> CollectionItem:
        """Add bare data into the managed collection."""
        if data is None:
            raise ItemAdditionError(
                f"Adding to {CollectionCategory.TASK_CONFIGURATION} requires "
                f"data"
            )
        if name is not None:
            raise ItemAdditionError(
                f"Cannot use an explicit item name when adding to "
                f"{CollectionCategory.TASK_CONFIGURATION}"
            )

        config = DebusineTaskConfiguration(**data)
        name = config.name()

        if replace:
            self.remove_items_by_name(
                name=name,
                child_types=[CollectionItem.Types.BARE],
                user=user,
                workflow=workflow,
            )

        try:
            return CollectionItem.objects.create_from_bare_data(
                category,
                parent_collection=self.collection,
                name=name,
                data=data,
                created_at=created_at,
                created_by_user=user,
                created_by_workflow=workflow,
                replaced_by=replaced_by,
            )
        except IntegrityError as exc:
            raise ItemAdditionError(str(exc))

    def do_remove_item(
        self,
        item: CollectionItem,
        *,
        user: User | None = None,
        workflow: WorkRequest | None = None,
    ) -> None:
        """Remove an item from the collection."""
        item.removed_by_user = user
        item.removed_by_workflow = workflow
        item.removed_at = timezone.now()
        item.save()


class ConfigurationLookup:
    """Machinery to look up task configuration items."""

    def __init__(self, collection: Collection) -> None:
        """Set the collection to use for lookups."""
        self.collection = collection
        self.templates = self.collection.child_items.active().filter(
            child_type=CollectionItem.Types.BARE
        )
        self.candidates = (
            self.collection.child_items.active()
            .filter(child_type=CollectionItem.Types.BARE)
            .annotate(
                tags_provided=Coalesce(
                    "data__tags_provided", Value("[]"), output_field=JSONField()
                )
            )
            .annotate(
                tags_required=Coalesce(
                    "data__tags_required", Value("[]"), output_field=JSONField()
                )
            )
        )

    def set_tags_provided(self, tags: ABCCollection[str]) -> None:
        """Set the set of task-provided tags used for filtering."""
        self.candidates = self.candidates.filter(
            tags_provided__contained_by=sorted(tags)
        )

    def set_tags_required(self, tags: ABCCollection[str]) -> None:
        """Set the set of task-required tags used for filtering."""
        self.candidates = self.candidates.filter(
            tags_required__contained_by=sorted(tags)
        )

    def lookup_config_by_name(
        self, name: str
    ) -> DebusineTaskConfiguration | None:
        """Lookup a DebusineTaskConfiguration object by name."""
        try:
            item = self.candidates.get(name=name)
        except CollectionItem.DoesNotExist:
            return None

        try:
            return DebusineTaskConfiguration(**item.data)
        except ValueError as exc:
            raise TaskConfigError(
                "debusine:task-configuration item does not validate", exc
            )

    def lookup_template(self, name: str) -> DebusineTaskConfiguration | None:
        """Lookup a DebusineTaskConfiguration template by name."""
        try:
            item = self.templates.get(name=f"template:{name}")
        except CollectionItem.DoesNotExist:
            return None

        try:
            return DebusineTaskConfiguration(**item.data)
        except ValueError as exc:
            raise TaskConfigError(
                "debusine:task-configuration item does not validate", exc
            )

    def lookup_templates(
        self,
        entry: DebusineTaskConfiguration,
        stack: tuple[str, ...] = (),
    ) -> Generator[DebusineTaskConfiguration]:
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
            if (template_entry := self.lookup_template(name)) is None:
                raise TaskConfigError(
                    f"{entry.name()} references missing template {name!r}"
                )
            if template_entry.use_templates:
                yield from self.lookup_templates(
                    template_entry, stack + (name,)
                )
            yield template_entry

    def list_configuration(
        self, name: str
    ) -> Generator[DebusineTaskConfiguration]:
        """
        Lookup DebusineTaskConfiguration objects for an item name.

        The resulting sequence also contains referenced template elements.
        """
        if (entry := self.lookup_config_by_name(name)) is None:
            return

        yield entry

        # Look up referenced templates
        yield from self.lookup_templates(entry)


class Changes(NamedTuple):
    """Computed changes to apply to task configuration."""

    #: Values to set if not already set
    default_values: dict[str, Any]
    #: Values to set regardless
    override_values: dict[str, Any]
    #: Extra tags to provide, with the ``workspace`` provenance
    provide_tags: set[str]
    #: Extra tags to require, with the ``workspace`` provenance
    require_tags: set[str]


def build_configuration(
    items: Iterable[DebusineTaskConfiguration],
) -> Changes:
    """Turn config items into configuration to apply to task data."""
    default_values: dict[str, Any] = {}
    override_values: dict[str, Any] = {}
    provide_tags: set[str] = set()
    require_tags: set[str] = set()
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

        # Collected extra provided and required tags
        provide_tags.update(config_item.provide_tags)
        require_tags.update(config_item.require_tags)

    return Changes(
        default_values=default_values,
        override_values=override_values,
        provide_tags=provide_tags,
        require_tags=require_tags,
    )


def apply_configuration(
    task_data: dict[str, Any],
    config_collection: Collection,
    task: DBTask[Any, Any],
) -> Changes:
    """
    Apply task configuration to task_data.

    :param task_data: the task data dict to configure, modified in place
    :param config_collection: the task configuration collection to use
    :param task: the task to use for task configuration lookups
    :returns: the set of changes that have been applied
    """
    # Compute the pre-configuration scheduler tags
    config_provided = make_task_provided_tagset()
    config_required = make_task_required_tagset()
    provided, required = task.compute_scheduler_tags()
    config_provided.add_candidates(provided)
    config_provided.finalize()
    config_required.add_candidates(required)
    config_required.finalize()

    # Build the base setup for looking up configuration entries
    lookup = ConfigurationLookup(config_collection)
    lookup.set_tags_provided(config_provided.tags)
    lookup.set_tags_required(config_required.tags)

    # Look up debusine:task-configuration items
    subject, context = task.get_task_configuration_subject_context()
    lookup_names = DebusineTaskConfiguration.get_lookup_names(
        task.TASK_TYPE, task.name, subject, context
    )
    config_items = itertools.chain.from_iterable(
        lookup.list_configuration(name) for name in lookup_names
    )

    # Turn items into a configuration to apply
    changes = build_configuration(config_items)

    # Apply default values (add missing values, but also replace explicit
    # None values)
    for k, v in changes.default_values.items():
        if task_data.get(k) is None:
            task_data[k] = v

    # Apply overrides
    task_data.update(changes.override_values)

    # Store the ID of the task configuration collection that was used
    task_data["task_configuration"] = config_collection.id

    return changes
