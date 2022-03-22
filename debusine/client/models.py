# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Models used by debusine client"""
import dataclasses
from dataclasses import dataclass
from datetime import datetime


class ValidationError(Exception):
    """Raised when the object is not valid"""


@dataclass
class ApiObject:
    """Represents an object received/sent to the server"""

    def __setattr__(self, name, value):
        """Set the attribute with the name and value

        :param name: field name
        :param value: value to be set
        :raises ValidationError: if the name is not defined in the object
        """
        if name not in self.__annotations__:
            raise ValidationError(
                f'"{name}" not defined in ' f'{type(self).__name__}'
            )

        super().__setattr__(name, value)

    def asdict(self, *, only_fields=None) -> dict:
        """Return dictionary with ApiObject data"""
        d = dataclasses.asdict(self)

        if not isinstance(
            only_fields,
            (list, type(None)),
        ):
            raise ValueError(
                'only_fields must be None (serializes all fields) or '
                'a list of fields'
            )

        # Delete unwanted keys from the dictionary
        # Uses "asdict" and then deletes to ensure deep copy
        if isinstance(only_fields, list):
            for key in list(d):
                if key not in only_fields:
                    del d[key]

        return d


@dataclass
class WorkRequest(ApiObject):
    """Declare a WorkRequest"""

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
        """Return representation of the object"""
        return f'WorkRequest: {self.id}'
