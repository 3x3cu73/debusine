.. _scheduler-tags-reference:

==============
Scheduler tags
==============

The Debusine scheduler matches tasks and workers using sets of required and
provided tags: a task can be assigned to a worker if the worker provides all
the tags that the task requires.

This is a reference documentation of well known tags that can be used for
matching. Tags are freeform strings, and site admins and workspace admins are
free to add custom ones to provides and requires.

Tags provided by workers
========================

* ``system:worker_type:{worker_type}``: type of worker, matching the task type
  that this worker can execute
* ``$task_name:version:$version``: the worker can execute the task with the
  given name and version

.. todo::

  $tasK_type:$task_name:available
  $tasK_type:$task_name:executor:$backend:available
  {task_name:="sign"}:available:purpose (when not OpenPGP)
  system:architectures:$architecture (build architecture)
