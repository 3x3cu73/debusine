# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Input fields for DB-side tasks."""

from typing import override

from debusine.artifacts.models import CollectionCategory
from debusine.client.models import LookupChildType
from debusine.db.tasks.models import DBInputCollectionSingle
from debusine.db.tasks.resolver import DBFieldResolver
from debusine.tasks.inputs import FieldResolver, serializers
from debusine.tasks.inputs.inputs import DataFieldInput
from debusine.tasks.models import BaseTaskData, LookupSingle


class TaskConfigurationCollection(
    DataFieldInput[LookupSingle, DBInputCollectionSingle | None]
):
    """Lookup the task configuration collection to use."""

    serializer = serializers.OptionalPydanticSerializer(DBInputCollectionSingle)

    @override
    def resolve(
        self, resolver: FieldResolver
    ) -> DBInputCollectionSingle | None:
        assert isinstance(resolver, DBFieldResolver)
        if (lookup := resolver.get_field(self)) is None:
            return None

        # Look up the debusine:task-configuration collection
        try:
            lookup_result = resolver.work_request.lookup_single(
                lookup=lookup,
                default_category=CollectionCategory.TASK_CONFIGURATION,
                expect_type=LookupChildType.COLLECTION,
            )
        except KeyError:
            if lookup != BaseTaskData.DEFAULT_TASK_CONFIGURATION_LOOKUP:
                raise
            else:
                return None

        return DBInputCollectionSingle.from_collection(
            lookup_result.collection, lookup=lookup, label=self.field
        )
