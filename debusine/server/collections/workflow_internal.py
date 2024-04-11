# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Manager for debusine:workflow-internal-PLACEHOLDER collections."""

import re
from typing import Any

from django.db import IntegrityError
from django.db.models import Q
from django.utils import timezone

from debusine.db.models import Artifact, CollectionItem, User
from debusine.server.collections.base import (
    CollectionManagerInterface,
    ItemAdditionError,
)


class WorkflowInternalManager(CollectionManagerInterface):
    """
    Manage collection of category debusine:workflow-internal-PLACEHOLDER.

    Skeleton/placeholder class for upcoming, unspecified collection,
    allowing to test `update-collection-with-artifacts`
    event_reactions.
    """

    COLLECTION_CATEGORY = "debusine:workflow-internal-PLACEHOLDER"
    VALID_ARTIFACT_CATEGORIES = frozenset(
        {"debusine:workflow-runtime-data-PLACEHOLDER"}
    )

    def do_add_artifact(
        self, artifact: Artifact, *, user: User, **kwargs: Any
    ) -> CollectionItem:
        """Add the artifact into the managed collection."""
        try:
            return CollectionItem.objects.create_from_artifact(
                artifact,
                parent_collection=self.collection,
                created_by_user=user,
                name=kwargs["name"],
                data={},
            )
        except IntegrityError as exc:
            raise ItemAdditionError(str(exc))

    def do_remove_artifact(
        self, artifact: Artifact, *, user: User | None = None
    ) -> None:
        """Remove the artifact from the collection."""
        CollectionItem.objects.filter(
            artifact=artifact,
            parent_collection=self.collection,
            removed_at__isnull=True,
        ).update(removed_by_user=user, removed_at=timezone.now())

    def lookup(self, query: str) -> CollectionItem | None:
        """
        Return one CollectionItem based on the query.

        :param query: `artifact-id:ID`.  If more than one possible
          CollectionItem matches the query (which is possible for
          `latest:` queries): return the most recently added one.

        """
        query_filter = Q(
            parent_collection=self.collection,
            child_type=CollectionItem.Types.ARTIFACT,
            category__in=self.VALID_ARTIFACT_CATEGORIES,
            removed_at__isnull=True,
        )

        if m := re.match(r"^artifact-id:(.+?)$", query):
            query_filter &= Q(artifact_id=m.group(1))
        else:
            raise LookupError(f'Unexpected lookup format: "{query}"')

        try:
            return CollectionItem.objects.filter(query_filter).latest(
                "created_at"
            )
        except CollectionItem.DoesNotExist:
            return None
