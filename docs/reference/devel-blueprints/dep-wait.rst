========================
Dependency-wait handling
========================

.. _task-delay:

Delay task
==========

This :ref:`wait task <explanation-tasks>` completes after its
``delay_until`` timestamp.

The ``task_data`` for this task may contain the following keys:

* ``delay_until`` (datetime, required): a timestamp on or after which this
  task may be run

As with other wait tasks, the scheduler marks it running (without assigning
a worker) as soon as possible after it is pending, after which it is
considered to be waiting for its event to happen.  Separately, it handles
the completion of this particular task directly, by marking it as
successfully completed if the current time is greater than or equal to its
``delay_until`` timestamp.

Sbuild workflow changes
=======================

The :ref:`sbuild workflow <workflow-sbuild>` gains a ``retry_delays`` field
in its task data, defined as in the :ref:`action-retry-with-delays` action.
If set, it adds a corresponding ``on_failure``
:ref:`action-retry-with-delays` action to each of the ``sbuild`` work
requests it creates.
