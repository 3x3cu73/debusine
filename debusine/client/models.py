# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Models used by debusine client."""
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Literal

import pydantic
from pydantic import BaseModel


class WorkRequest(BaseModel):
    """Declare a WorkRequest."""

    id: int = None
    created_at: datetime = None
    started_at: datetime = None
    completed_at: datetime = None
    duration: int = None
    status: str = None
    result: str = None
    worker: int = None
    task_name: str = None
    task_data: dict = None

    def __str__(self):
        """Return representation of the object."""
        return f'WorkRequest: {self.id}'


# TODO: re-use this from db/models.py, move it somewhere common
CALCULATE_HASH_CHUNK_SIZE = 1 * 1024 * 1024


def calculate_hash(local_file, hash_name: str):
    """Return hash (using algorithm hash_name) of local_file."""
    hasher = hashlib.new(hash_name)

    with open(local_file, "rb") as f:
        while chunk := f.read(CALCULATE_HASH_CHUNK_SIZE):
            hasher.update(chunk)

    return hasher.digest()


class FileModel(BaseModel):
    """Declare a File."""

    size: pydantic.conint(ge=0)  # newer Pydantic has NonNegativeInt constraint
    checksums: dict[str, pydantic.constr(max_length=255)]
    type: Literal["file"]

    @staticmethod
    def create(path: Path):
        """Return a FileModel for the file path."""
        return FileModel(
            size=path.stat().st_size,
            checksums={"sha256": calculate_hash(path, "sha256").hex()},
            type="file",
        )


class ArtifactRequest(BaseModel):
    """Declare an ArtifactRequest: client sends it to the server."""

    category: str
    workspace: str = None
    files: dict[str, FileModel]
    data: dict = None


class ArtifactResponse(BaseModel):
    """Declare an ArtifactResponse: server sends it to the client."""

    id: int
    workspace: str
    files_to_upload: list[str]
