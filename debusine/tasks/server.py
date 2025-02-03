# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""
Server-side database interaction for worker tasks.

Worker tasks mostly run on external workers, but they also run some
pre-dispatch code on the server which needs to access the database.  To
avoid having to import Django from :py:mod:`debusine.tasks`, we define an
interface that is implemented by server code.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING, overload

from debusine.artifacts.models import ArtifactData, CollectionCategory
from debusine.tasks.models import LookupMultiple, LookupSingle

if TYPE_CHECKING:
    from debusine.db.models import Collection, WorkRequest


@dataclass
class ArtifactInfo:
    """Information about an artifact."""

    id: int
    category: str
    data: ArtifactData


class MultipleArtifactInfo(tuple[ArtifactInfo, ...]):
    """Information about multiple artifacts."""

    def get_ids(self) -> list[int]:
        """Return the ID of each artifact."""
        return [item.id for item in self]


class TaskDatabaseInterface(ABC):
    """Interface for interacting with the database from worker tasks."""

    @overload
    @abstractmethod
    def lookup_single_artifact(
        self,
        lookup: LookupSingle,
        default_category: CollectionCategory | None = None,
    ) -> ArtifactInfo: ...

    @overload
    @abstractmethod
    def lookup_single_artifact(
        self,
        lookup: None,
        default_category: CollectionCategory | None = None,
    ) -> None: ...

    @abstractmethod
    def lookup_single_artifact(
        self,
        lookup: LookupSingle | None,
        default_category: CollectionCategory | None = None,
    ) -> ArtifactInfo | None:
        """Look up a single artifact using :ref:`lookup-single`."""

    @abstractmethod
    def lookup_multiple_artifacts(
        self,
        lookup: LookupMultiple | None,
        default_category: CollectionCategory | None = None,
    ) -> MultipleArtifactInfo:
        """Look up multiple artifacts using :ref:`lookup-multiple`."""

    @overload
    @abstractmethod
    def lookup_single_collection(
        self,
        lookup: LookupSingle,
        default_category: CollectionCategory | None = None,
    ) -> int: ...

    @overload
    @abstractmethod
    def lookup_single_collection(
        self,
        lookup: None,
        default_category: CollectionCategory | None = None,
    ) -> None: ...

    @abstractmethod
    def lookup_single_collection(
        self,
        lookup: LookupSingle | None,
        default_category: CollectionCategory | None = None,
    ) -> int | None:
        """Look up a single collection using :ref:`lookup-single`."""

    def lookup_singleton_collection(
        self, category: CollectionCategory
    ) -> int | None:
        """Look up a singleton collection for `category`, if it exists."""
        try:
            return self.lookup_single_collection(f"_@{category}")
        except KeyError:
            return None

    @abstractmethod
    def get_server_setting(self, setting: str) -> str:
        """Look up a Django setting (strings only)."""


class ServerSideTaskDatabaseInterface(TaskDatabaseInterface, ABC):
    """TaskDatabaseInterface with server-side database access."""

    work_request: "WorkRequest"

    def apply_configuration(
        self, task_data: dict[str, Any], config_collection: "Collection"
    ) -> dict[str, Any]:
        """
        Apply task configuration from config_collection.

        :param task_data: the original task data
        :param config_collection: the Collection with configuration data
        :return: the new task data with configuration applied
        """
        # TODO: look up matching collection items
        # TODO: look up referenced templates
        # TODO: build the configuration stack
        # TODO: flatten the configuration stack into a configuration entry
        new_task_data = task_data.copy()
        # TODO: default_values, override_values = get_merged_task_configuration()
        default_values: dict[str, Any] = {}
        override_values: dict[str, Any] = {}

        # Apply default values (add missing values, but also replace explicit
        # None values)
        for k, v in default_values.items():
            # TODO: is this intentionally checking for existing values set to
            # None, or can it be new_task_data.setdefault(k, v)?
            if new_task_data.get(k) is None:
                new_task_data[k] = v

        # Apply overrides
        new_task_data.update(override_values)
        return new_task_data
