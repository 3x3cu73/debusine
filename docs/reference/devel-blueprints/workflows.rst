===========================
Implementation of workflows
===========================

Underlying concepts
===================

The basic concepts have been introduced in :ref:`explanation-workflows`
but there are other concepts involved if you start digging into how
workflows are implemented.

Workflow implementation
-----------------------

On the Python side, a workflow is orchestrated by a subclass of
``Workflow``. This is a class that is in charge of:

* creating the (set of) ``WorkRequest``
* analyzing the results of any completed ``WorkRequest``
* possibly extending/modifying the graph of work requests after this analysis

It is passed a ``WorkflowInstance`` to manage; it has direct
database-access and can thus analyze all the data related to the workflow.

When a workflow is instantiated, the ``Workflow`` object lays out an execution
plan under the form of a directed acyclic graph of ``WorkRequest``. All
the work requests start in the ``blocked`` status using the ``deps``
unblock strategy and must have at least one dependency (even if only on a
synchronization point representing the workflow's entry point).

Special work requests
---------------------

Server-side task
~~~~~~~~~~~~~~~~

While worker-side tasks can be scheduled by any user, only ``Workflow``
objects can schedule execution of server-side tasks.

Server-side tasks have database access and are fed their parent
``WorkflowInstance``: they can thus analyze all the completed work requests
and the generated artifacts, they can also consume and generate runtime
data that will be available for other steps in the workflow.

Workflow callback
~~~~~~~~~~~~~~~~~

This is a special kind of work request: when it becomes executable,
it runs (either inline in the scheduler or in a celery task) the
``Workflow`` orchestrator which is then allowed to alter the graph of work
requests. It can add additional work requests in the workflow instance,
perhaps after analyzing the results of previously-completed work requests.

This special work request is identified with its ``task_name`` being
``internal:workflow``. Its associated ``task_data`` is an empty
dictionary.

The ``Workflow`` object to use is identified by looking up its name on the
associated ``WorkflowInstance``.

Synchronization point
~~~~~~~~~~~~~~~~~~~~~

This is a work request that does nothing. It main use is to provide
synchronization points in a graph of blocked work requests. In particular
they are systematically used to represent the entry or exit
points of sub-workflows or of groups of related work requests.

When such a work request becomes pending, it is immediately marked as
completed, thus unblocking work requests that depend on it.

This work request typically has metadata explaining its purpose and
influencing the rendering of the workflow's visual representation.

This kind of work request is identified with its ``task_name`` being
``internal:synchronization-point``. Its associated ``task_data`` is an
empty dictionary.

Advanced workflows
------------------

Advanced workflows can be created by combining multiple limited-purpose
workflows.

Sub-workflows are integrated in the general graph of their parent workflow
by adding dependencies between nodes of the two graphs:

* the entry-point of the sub-workflow should have one or more
  dependencies on work requests of the parent workflow
* optionally, if something needs to happen after completion of the
  sub-workflow, one or more work requests of the parent workflow
  can have a dependency on the exit-point of the sub-workflow

From a user interface perspective, sub-workflows are typically hidden as a
single step in the visual representation of the parent's workflow.

Group of work requests
----------------------

When a workflow generates a large number of related/similar work requests,
it might want to hide all those work requests behind a group that would
appear a single step in the visual representation of the workflow. Groups,
much like sub-workflows, rely on two synchronization points serving as entry
and exit points for the group.

Database models
===============

WorkflowTemplate
----------------

The ``WorkflowTemplate`` model has (at least) the following fields:

* ``name``: a unique name given to the workflow within the workspace
* ``workspace``: a foreign key to the workspace containing the workflow
* ``workflow_name``: a name that refers back to the ``Workflow`` class to
  use to manage the execution of the workflow
* ``workflow_data``: JSON dict field representing a subset of the parameters
  needed by the workflow that cannot be overridden by the
  ``WorkflowInstance``

WorkflowInstance
----------------

The ``WorkflowInstance`` model copies the following fields from
``WorkflowTemplate``:

* ``workspace``
* ``workflow_name``
* ``workflow_data``: JSON dict field to represent the parameters
  (obtained by combining the user-supplied data and the
  ``WorkflowTemplate``-imposed data)

It also has the following additional fields:

* ``entry_point`` and ``exit_point`` (required): foreign keys to ``WorkRequest``
  for synchronization points that represent the start and the end of the
  workflow.
* ``internal_collection``: foreign key to a ``Collection`` used to store
  runtime data of the workflow: bare items can be used to store arbitrary
  JSON data, while artifact items can help to share artifacts between all
  the tasks (and help retain them for long-running workflows)
* ``expiration_delay``: minimal time where workflow is kept after
  completion
* ``created_at``: creation timestamp
* ``created_by_user``: user that created the workflow
* ``completed_at``: timestamp when workflow was either aborted or completed
* ``status``: running / aborted / completed
* ``result``: success / failure / error / neutral

.. note::

   The artifacts referenced through the internal collection should not
   expire while the workflow is running. But they should be allowed to
   expire once the workflow expiration delay is over.

   This will likely require to be able to flag a collection as not
   retaining their contained artifacts. And the delete-expired-artifact
   will thus have to be able to remove artifacts from collections that
   do not retain their artifacts.

   Workflow instances can only expire when their internal collection no
   longer contains any artifact. Otherwise the workflow instance is kept
   to facilitate the analysis of (the origin of) artifacts that were created
   by the workflow.

WorkRequest
-----------

The new ``workflow_data`` field is expected to support the following keys:

* ``allow_failure`` (optional, defaults to False): boolean indicating what
  to do with the parent workflow if the work request fails. If true, the
  workflow can continue, otherwise the workflow is interrupted.
* ``display_name``: name of the step in the visual representation of the
  workflow
* ``role``: indicate that the work request has a special role. Allowed
  values are ``entry-point``, ``exit-point``, ``other-point``.
* ``entity``: when role is entry-point or exit-point, documents the kind
  of entity that it refers to. Allowed values are ``workflow`` or
  ``group``.

The new ``event_reactions`` field is a dictionary mapping events
to a list of actions. Each action is described with a dictionary where the
``action`` key defines the action to perform and where the remaining keys are
used to define the specifics of the action to be performed. See section
below for details. The supported events are the following:

* ``on_success``: event triggered when the work request completes
  successfully
* ``on_failure``: event triggered when the work request fails or errors
  out

Supported actions
~~~~~~~~~~~~~~~~~

``send-notification``
^^^^^^^^^^^^^^^^^^^^^

Sends a notification of the event using an existing notification channel.

* ``channel``: name of the notification channel to use
* ``data``: parameters for the notification method

``update-collection-with-artifacts``
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Adds or replaces artifact-based collection items with artifacts generated
by the current work request.

* ``collection_id`` (required): collection to update
* ``name_template`` (string, optional): template used to generate the name for the collection
  item associated to a given artifact. Uses the ``str.format`` templating
  syntax (with variables inside curly braces).
* ``variables`` (dict, optional): definition of variables to prepare to be able to
  compute the name for the collection item. Each key is the name of the
  variable and each value is a *JSON path query* to execute against the
  ``data`` dictionary of the target artifact in order to compute the value
  of the variable.
* ``artifact_filters`` (dict, required): this parameter makes it possible
  to identify a subset of generated artifacts to add to the collection.
  Each key-value represents a specific Django's ORM filter query against
  the Artifact model so that one can run
  ``work_request.artifact_set.filter(**artifact_filters)`` to
  identify the desired set of artifacts.

.. note::

   When the ``name_template`` key is not provided, it is expected that
   the collection will compute the name for the new artifact-based
   collection item. Some collection categories might not even allow you to
   override the name.

As an example, you could register all the binary packages having
``Section: python`` and a dependency on libpython3.12 out of a ``sbuild``
task with names like ``$PACKAGE_$VERSION`` by using this action::

    action: 'update-collection-with-artifacts'
    artifact_filters:
      category: 'debian:binary-package'
      data__deb_fields__Section: 'python'
      data__deb_fields__Depends__contains: 'libpython3.12'
    collection_id: 123
    name_template: '{package}_{version}'
    variables:
      package: 'deb_fields.Package'
      version: 'deb_fields.Version'

Expected changes
================

* The work-request-completed view should perform extra work:

  * execute the ``event_reactions`` actions
  * lookup work requests that depend on the completed work request and
    unblock them if no other work request is blocking them

* The scheduler needs to learn to deal with *synchronization points*. They
  don't need any worker to be executed. They should likely be dealt in a
  quick background task that can be scheduled as soon as we unblock such a
  work request.

* The scheduler needs to learn to deal with *workflow callbacks*. It's not
  clear whether they should be handled like a full server-side work request:
  they are heavier than synchronization points, but lighter than
  server-side work requests. They are also internal machinery that doesn't
  need to be exposed in the visual representation of workflows.

  They could be batched together with *synchronization points* in a celery
  queue grouping all scheduling-related tasks.

* Work requests for tasks whose names are starting with ``internal:``
  should be hidden from the web interface (this will exclude
  synchronization points and workflow callbacks, avoiding clutter in
  those views).

* The current logic for dealing with notifications should be replaced with
  the new ``event_reactions`` mechanism. The API to POST a new
  WorkRequest should accept that new field, ensuring that it only contains
  ``send-notification`` actions (other actions being restricted, they
  can only be added through workflows). The ``debusine
  create-work-request`` CLI should be updated to have a new command line
  parameter ``--events-reactions PATH`` pointing to a YAML file with the
  desired content for that field.

Validation of the design for various expected steps
===================================================

.. todo::

   Consider some of the steps that we expect to implement and double check
   that they can be implemented in such a framework.
