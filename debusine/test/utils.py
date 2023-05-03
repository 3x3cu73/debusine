#  Copyright 2022 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.
"""Utility functions for tests."""
from datetime import datetime, timedelta, timezone
from typing import Iterator

from debusine.client.models import ArtifactResponse, WorkRequestResponse


def data_generator(size: int) -> Iterator[bytes]:
    """
    Return a data generator of size bytes.

    Each time generates different data.
    """
    data = ""
    number = 0

    while True:
        data += str(number)
        number += 1

        if len(data) >= size:
            yield data.encode("ascii")[0:size]
            data = ""


def yesterday() -> datetime:
    """Return datetime of yesterday."""
    return datetime.now(timezone.utc) - timedelta(days=1)


def tomorrow() -> datetime:
    """Return datetime of tomorrow."""
    return datetime.now(timezone.utc) + timedelta(days=1)


def date_time_to_isoformat_rest_framework(value: datetime):
    """
    Django REST serialize datetime in a specific way.

    It is reimplemented (simplified) here for Debusine tests.
    See rest_framework/fields.py, DateTimeField.to_representation.
    """
    value = value.isoformat()
    if value.endswith("+00:00"):
        value = value[:-6] + "Z"

    return value


def create_artifact_response(**kwargs) -> ArtifactResponse:
    """Return an ArtifactResponse. Use defaults for certain fields."""
    kwargs.setdefault("category", "Testing")
    kwargs.setdefault("data", {})
    kwargs.setdefault("files_to_upload", [])
    kwargs.setdefault("created_at", datetime.utcnow())
    kwargs.setdefault("workspace", "Testing")
    kwargs.setdefault("download_tar_gz_url", "https://example.com/some-path")

    return ArtifactResponse(**kwargs)


def create_work_request_response(**kwargs) -> WorkRequestResponse:
    """Return a WorkRequestResponse. Use defaults for certain fields."""
    kwargs.setdefault("created_at", datetime.utcnow())
    kwargs.setdefault("status", "pending")
    kwargs.setdefault("result", "")
    kwargs.setdefault("task_name", "sbuild")
    kwargs.setdefault("task_data", {})
    kwargs.setdefault("artifacts", [])

    return WorkRequestResponse(**kwargs)
