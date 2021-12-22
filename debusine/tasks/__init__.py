# -*- coding: utf-8 -*-
# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Collection of tasks that can be executed by debusine."""

import logging

import jsonschema


class TaskConfigError(Exception):
    """Halt the task due to invalid configuration"""


class Task:
    """
    Base class for tasks

    A Task object serves two purpose: encapsulating the logic of what
    needs to be done to execute the task (cf :py:method:`configure`
    and :py:method:`execute` that are run on a worker), and supporting the
    scheduler by determining if a task is suitable for a given worker. That is
    done in a two-step proces, collating metadata from each worker (with the
    :py:method:`analyze_worker` method that is run on a worker) and then,
    based on this metadata, see if a task is suitable (with
    :py:method:`can_run_on` that is executed on the scheduler).
    """

    TASK_VERSION = None
    TASK_DATA_SCHEMA = {}

    def __init__(self):
        """Initialise the task"""
        self.data = None
        self.name = self.__class__.__name__.lower()
        self.logger = logging.getLogger("debusine.tasks")

    def prefix_with_task_name(self, text: str) -> str:
        """:return: the ``text`` prefixed with the task name and a colon."""
        return f"{self.name}:{text}"

    def analyze_worker(self) -> dict:
        """Return dynamic metadata about the current worker.

        This method is called on the worker to collect information about the
        worker. The information is stored as a set of key-value pairs in a
        dictionary.

        That information is then reused on the scheduler to be fed to
        :py:method:`can_run_on` and determine if a task is suitable to be
        executed on the worker.

        Derived objects can extend the behaviour by overriding
        the method, calling ``metadata = super().analyze_worker()``,
        and then adding supplementary data in the dictionary.

        To avoid conflicts on the names of the keys used by different tasks
        you should use key names obtained with
        ``self.prefix_with_task_name(...)``.

        :return: a dictionary describing the worker
        :rtype: dict
        """
        version_key_name = self.prefix_with_task_name("version")
        return {
            version_key_name: self.TASK_VERSION,
        }

    def can_run_on(self, worker_metadata: dict) -> bool:
        """
        Check if the specified worker can run the task.

        This method shall take its decision solely based on the supplied
        ``worker_metadata`` and on the configured task data (``self.data``).

        The default implementation returns always True except if there's
        a mismatch between the :py:attribute:TASK_VERSION on the scheduler
        side and on the worker side.

        Derived objects can implement further checks by overriding the method
        in the following way::

            if not super().can_run_on(worker_metadata):
                return False

            if ...:
                return False

            return True

        :param dict worker_metadata: The metadata collected from the worker by
            running:py:method:`analyze_worker` on all the tasks on the worker
            under consideration.
        :return: the boolean result of the check
        :rtype: bool
        """
        version_key_name = self.prefix_with_task_name("version")

        if worker_metadata.get(version_key_name) != self.TASK_VERSION:
            return False

        return True

    def configure(self, task_data):
        """Configure the task with the supplied ``task_data``.

        The supplied data is first validated against the JSON
        schema defined in the TASK_DATA_SCHEMA class attribute.
        If validation fails, a TaskConfigError is raised. Otherwise,
        the supplied `task_data` is stored in the `data` attribute.

        Derived objects can extend the behaviour by overriding
        the method and calling ``super().configure(task_data)``.

        :param dict task_data: The supplied data describing the task.
        :raises TaskConfigError: if the JSON schema is not respected.
        """
        try:
            jsonschema.validate(task_data, self.TASK_DATA_SCHEMA)
        except jsonschema.ValidationError as e:
            raise TaskConfigError(e.message)

        self.data = task_data

    def execute(self) -> bool:
        """
        Execute the requested task.

        The task must first have been configured. It is allowed to take
        as much time as required.

        :return: True to indicate success, False for a failure
        :rtype: bool
        """
        raise NotImplementedError()


def is_valid_task_name(task_name):
    """Return True if the task_name is valid, False otherwise."""
    raise NotImplementedError()
