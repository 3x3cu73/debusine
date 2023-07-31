# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Utils related to Sbuild generated files."""

from pathlib import Path
from typing import Optional

import debian.deb822 as deb822

from debusine.client import utils


def read_changes(build_directory: Path) -> deb822.Changes:
    """Find the file .changes in build_directory, read and return it."""
    changes_path = utils.find_file_suffixes(build_directory, [".changes"])

    with open(changes_path) as changes_file:
        changes = deb822.Changes(changes_file)
        return changes


def read_dsc(dsc_path: Optional[Path]) -> Optional[deb822.Dsc]:
    """
    If dsc_path is not None: read the file and return the contents.

    If the dsc does not have at least "source" and "version" return None.
    """
    if dsc_path is None:
        return None

    with open(dsc_path) as dsc_file:
        dsc = deb822.Dsc(dsc_file)

        if "source" in dsc and "version" in dsc:
            # At least "source" and "version" must exist to be a valid
            # dsc file in the context of Sbuild task.
            return dsc

    return None


def find_dsc(dsc_path: Optional[Path], directory: Path) -> Path:
    """
    Find dsc file and return Path to it.

    :param dsc_path: If it's not None: returns it
    :param directory: If dsc_path was None: find a .dsc file and return it
    :return: path to the dsc file
    """
    return dsc_path or utils.find_file_suffixes(directory, [".dsc"])
