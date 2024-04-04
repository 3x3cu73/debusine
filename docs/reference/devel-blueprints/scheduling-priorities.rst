=====================
Scheduling priorities
=====================

Automated QA tasks should have a lower priority than user-submitted tasks,
and it's easy to imagine other ways in which debusine might want to order a
long queue of work requests.  Administrators may also want to adjust
individual work requests to jump the queue.

It's important that the scheduler should still be able to efficiently decide
which work request to schedule next for a given worker; this should remain a
single SQL query without too many joins.

Scheduling can easily become a complex theoretical problem, but we try to
stick with a simple strategy that gives us enough flexibility for most
purposes.

Approach
--------

Work requests have a base priority and a priority adjustment.  The former is
set automatically, and the latter by administrators.  The effective priority
of a work request is the sum of its base priority and its priority
adjustment.  The scheduler considers eligible tasks in descending order of
effective priority.

Base priorities are normally set by workflows.  Work requests that form part
of the same workflow default to having the same base priority, but can be
adjusted by workflow orchestrators.

Separating the priority adjustment from the base priority allows us to tell
more easily when effective priorities have been adjusted manually.

WorkRequest changes
-------------------

The ``WorkRequest`` model gains a ``priority_base`` field, which is set when
the work request is created and never changed.  If not explicitly set by a
workflow template or a workflow orchestrator, it defaults to its parent work
request's effective priority (computed at creation time); if there is no
parent work request, it defaults to 0.

It also gains a ``priority_adjustment`` field, defaulting to 0.  This may be
set by administrators.

WorkflowTemplate changes
------------------------

The ``WorkflowTemplate`` model gains a ``priority`` field, defaulting to 0.
Work requests created from this template use this as their initial base
priority.  This can be set by administrators, and it is expected that
workflows used by automated QA tasks would be given a negative priority.

When workflow orchestrators lay out an execution plan, they may adjust the
base priority of each resulting work request relative to the parent work
request's effective priority.  For example, an orchestrator planning several
different kinds of tasks might choose to give quicker static analysis tasks
a slightly higher base priority than slower dynamic analysis tasks.

Scheduler changes
-----------------

The scheduler orders eligible ``WorkRequest`` rows by descending
``priority_base + priority_adjustment`` (which should be indexed).
