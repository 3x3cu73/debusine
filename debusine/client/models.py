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

    def asdict(self) -> dict:
        """
        Return the ApiObject serialized as dictionary

        The key _id is renamed to id
        """
        as_dict = {}

        for key, value in dataclasses.asdict(self).items():
            as_dict[key] = value

        return as_dict


@dataclass
class WorkRequest(ApiObject):
    """Declare a WorkRequest"""

    id: int
    created_at: datetime = None
    started_at: datetime = None
    completed_at: datetime = None
    status: str = None
    result: str = None
    worker: int = None
    task_name: str = None
    task_data: dict = None

    def __str__(self):
        """Return representation of the object"""
        return f'WorkRequest: {self.id}'
