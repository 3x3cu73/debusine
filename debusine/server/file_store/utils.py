# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Utility functions related to file storages."""
import hashlib

CALCULATE_HASH_CHUNK_SIZE = 1 * 1024 * 1024


def calculate_hash(local_file, hash_name: str):
    """Return hash (using algorithm hash_name) of local_file."""
    hasher = hashlib.new(hash_name)

    with open(local_file, "rb") as f:
        while chunk := f.read(CALCULATE_HASH_CHUNK_SIZE):
            hasher.update(chunk)

    return hasher.digest()
