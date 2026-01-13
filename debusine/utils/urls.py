# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""URL manipulation utilities."""

import re
from typing import Literal, Self

re_url_path_sep = re.compile(r"/+")


class URLPath:
    """
    Store and manipulate the path component of a URL.

    It behaves as a list of split path components.
    """

    #: True if the path refers to a file, False if it refers to a directory
    is_file: bool

    def __init__(
        self,
        path: str = "",
        is_file: bool | Literal["autodetect"] = "autodetect",
    ) -> None:
        """
        Construct a URLPath from a path string.

        :param path: the path component of a parsed URL
        :param is_file: if the path refers to a file or a directory. If unset,
          it will be autodetected by checking if path ends with a slash

        Multiple consecutive slashes in the path are treated like a single
        slash instead of empty path components.

        Leading slashes in path are ignored.
        """
        stripped_path = path.strip("/")
        self.path = (
            re_url_path_sep.split(stripped_path) if stripped_path else []
        )
        if is_file == "autodetect":
            self.is_file = bool(stripped_path) and not path.endswith("/")
        else:
            self.is_file = is_file

    def __str__(self) -> str:
        """
        Return the path as a string.

        Paths referring to a directory will end with a trailing slash.
        """
        res = "/".join(self.path)
        if not self.is_file:
            res += "/"
        return res

    def __len__(self) -> int:
        """Return the number of path components."""
        return len(self.path)

    def __getitem__(self, idx: int) -> str:
        """Return a path component by its list index."""
        return self.path[idx]

    def __add__(self, value: "URLPath") -> "URLPath":
        """
        Append two URLPath objects.

        If the first object is a file, the file component is removed.
        """
        if not isinstance(value, URLPath):
            return NotImplemented
        res = URLPath()
        if self.is_file:
            res.path += self.path[:-1]
        else:
            res.path += self.path
        res.path += value.path
        res.is_file = value.is_file
        return res

    def __iadd__(self, value: "URLPath") -> Self:
        """In-place append."""
        if not isinstance(value, URLPath):
            return NotImplemented
        if self.is_file:
            self.pop()
        self.path += value.path
        self.is_file = value.is_file
        return self

    def pop(self) -> None:
        """Remove the last element from the path."""
        self.is_file = False
        if self.path:
            self.path.pop()
