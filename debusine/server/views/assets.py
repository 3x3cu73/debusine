# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Views for the server application: assets."""

from copy import copy
from typing import Any

from rest_framework.serializers import BaseSerializer

from debusine.assets.models import AssetCategory
from debusine.db.models import Asset
from debusine.db.models.assets import AssetQuerySet
from debusine.server.serializers import AssetSerializer
from debusine.server.views.base import BaseAPIView, GetOrCreateAPIView


class AssetView(GetOrCreateAPIView[Asset], BaseAPIView):
    """View used to get or create artifacts."""

    serializer_class = AssetSerializer

    def get_queryset(self) -> AssetQuerySet[Any]:
        """Get the query set for this view."""
        return Asset.objects.in_current_scope()

    def get_existing_object(self, serializer: BaseSerializer[Asset]) -> Asset:
        """
        If there is an existing object matching Serializer, return it.

        If not, raise ObjectDoesNotExist.
        """
        data = copy(serializer.validated_data)
        match data["category"]:
            case AssetCategory.SIGNING_KEY:
                obj = self.get_queryset().get(
                    category=data["category"],
                    data__purpose=data["data"].get("purpose", None),
                    data__fingerprint=data["data"].get("fingerprint", None),
                )
            case _:  # pragma: no cover
                raise NotImplementedError(
                    f"Unable to locate assets of category '{data['category']}'"
                )
        assert isinstance(obj, Asset)
        return obj
