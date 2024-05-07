# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""The collection manager for debian:environments collections."""

from typing import Any

from django.db import IntegrityError
from django.db.models import Q
from django.utils import timezone

from debusine.db.models import Artifact, CollectionItem, User
from debusine.server.collections.base import (
    CollectionManagerInterface,
    ItemAdditionError,
)


class DebianEnvironmentsManager(CollectionManagerInterface):
    """Manage collection of category debian:environments."""

    COLLECTION_CATEGORY = "debian:environments"
    VALID_ARTIFACT_CATEGORIES = frozenset(
        {
            "debian:system-tarball",
            "debian:system-image",
        }
    )

    def do_add_artifact(
        self,
        artifact: Artifact,
        *,
        user: User,
        variables: dict[str, Any] | None = None,
        name: str | None = None,  # noqa: U100
        replace: bool = False,
    ) -> CollectionItem:
        """
        Add the artifact into the managed collection.

        :param artifact: artifact to add
        :param user: user adding the artifact to the collection
        :param variables: may include `codename` to set the codename of the
          distribution version, or `variant` to indicate what kind of tarball
          or image this is
        :param replace: if True, replace an existing item with the same name
        """
        artifact_data = artifact.data

        if variables is not None and "codename" in variables:
            codename = variables["codename"]
        else:
            codename = artifact_data["codename"]
        if variables is not None and "variant" in variables:
            variant = variables["variant"]
        else:
            variant = None
        architecture = artifact_data["architecture"]

        if artifact.category == "debian:system-tarball":
            format_ = "tarball"
        else:
            assert artifact.category == "debian:system-image"
            format_ = "image"

        data = {
            "codename": codename,
            "architecture": architecture,
            "variant": variant,
        }

        name_elements = [format_, codename, architecture]
        if variant is not None:
            name_elements.append(variant)
        name = ":".join(name_elements)

        if replace:
            try:
                old_artifact = (
                    CollectionItem.active_objects.filter(
                        parent_collection=self.collection,
                        child_type=CollectionItem.Types.ARTIFACT,
                        name=name,
                    )
                    .latest("created_at")
                    .artifact
                )
            except CollectionItem.DoesNotExist:
                pass
            else:
                assert old_artifact is not None
                self.remove_artifact(old_artifact, user=user)

        try:
            return CollectionItem.objects.create_from_artifact(
                artifact,
                parent_collection=self.collection,
                name=name,
                data=data,
                created_by_user=user,
            )
        except IntegrityError as exc:
            raise ItemAdditionError(str(exc))

    def do_remove_artifact(
        self,
        artifact: Artifact,
        *,
        user: User | None = None,
    ):
        """Remove the artifact from the collection."""
        # Retention logic will remove the artifact, now only marked as
        # removed
        CollectionItem.objects.filter(
            artifact=artifact, parent_collection=self.collection
        ).update(removed_by_user=user, removed_at=timezone.now())

    def do_lookup(self, query: str) -> CollectionItem | None:
        """
        Return one CollectionItem based on the query.

        :param query: Examples "tarball:CODENAME:ARCH",
          "tarball:CODENAME:ARCH:VARIANT". If more than one possible
          CollectionItem matches the query: return the most recently added
          one.
        """
        if query.count(":") not in (2, 3):
            raise LookupError(f'Unexpected number of : in "{query}"')

        format_, codename, arch, *variant_or_empty_list = query.split(":")
        variant = variant_or_empty_list[0] if variant_or_empty_list else None

        if format_ == "tarball":
            category = "debian:system-tarball"
        elif format_ == "image":
            category = "debian:system-image"
        else:
            raise LookupError(f'Unexpected format: "{format_}" in "{query}"')

        query_filter = (
            Q(parent_collection=self.collection)
            & Q(category=category)
            & Q(data__codename=codename)
            & Q(data__architecture=arch)
            & Q(data__variant=variant)
            & Q(child_type=CollectionItem.Types.ARTIFACT)
        )

        try:
            return CollectionItem.active_objects.filter(query_filter).latest(
                "created_at"
            )
        except CollectionItem.DoesNotExist:
            return None
