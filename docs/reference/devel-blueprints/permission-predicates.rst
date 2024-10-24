.. _permission-predicates-blueprint:

=====================
Permission predicates
=====================

The :ref:`permission management blueprint <permission-management-blueprint>`
introduces the concept of permission predicates, that are functions that check
whether a user can perform an operation on a resource, based mainly on the
roles their groups have on it.

This document is about the design of permission predicates.

This is a hard design problem because there are many ways of implementing
permission checking functions, all in principle equally valid.

Because permission checking is just being introduced in Debusine, we have
little data on how they would most efficiently be used.

Before proposing an implementation strategy, this document attempts to map the
ways permission predicates are expected to be used, and restrict their possible
initial uses in order to narrow down the range of possible implementations.

See :ref:`permission-management-blueprint-initial-roles` for an initial idea of
roles and associated actions, which is useful as context for this design
discussion.


Mapping the problem
===================

Roles can be delegated
----------------------

Checking for permissions on a resource does not only depend on the roles the
user has on that resource, because roles can be delegated to other resources:

* Having roles on a **scope** gives permissions over workspaces,
  collections, artifacts, workflows, and so on, without needing direct roles over them.
* Having roles on a **workspace** gives permissions over collections,
  artifacts, workflows, and so on, without needing direct roles over them.

In fact, at least at the beginning most permission checking on Debusine
resources will rely on delegating permissions from roles on containing
resources, since user stories that require more nuanced delegation of
permissions are not in our immediate implementation range.

Note that there may be special situations where delegation is disabled, such as
embargoed workspaces not visible by default except to their direct members, to
prevent accidental data exposure. Delegation would still be a main way of
operation, to avoid the complexity of micromanaging group roles on each
resource.

We do not only check roles
--------------------------

On top of roles, we also check:

* ``User.is_superuser`` and ``context.admin_mode``, which disable permission
  checks. Note that we may not want to use ``is_superuser`` directly, and only
  treat ``is_superuser`` as a "sudoer" marker that allows the user to activate
  superuser powers only when needed: that way an admin can use the same account
  for ordinary use, without fears of accidental exercise of powers.
* ``Workspace.public``, which gives permissions on a workspace which may be
  different from the one given by roles, and the visibility of collections,
  artifacts, workflows, and so on may delegate to it.

We test permissions on individual resources
-------------------------------------------

Predicates can be used to test permissions on an individual resource: can the
user display the contents of the collection being requested? Can the user write
to it?

We list resources for which we have permissions
-----------------------------------------------

Predicates can be used to list resources to display for UI navigation or
selection lists in forms. For example:

* list visible workspaces
* list executable workflows
* list writable collections as targets for a workflow
* list groups of the current users

Testing individual resources mainly uses the current context
------------------------------------------------------------

Most per-resource permission checking will happen based on the current
application context: "can the current user, in the current scope and workspace,
perform the given action on this resource?"

This is likely to happen frequently over the course of a request, and can
benefit from caching to avoid hitting the database on each resource to be
checked, especially since permissions on containing resources are likely to be
sufficient to grant permissions in most cases via delegation.

For client commands such as
``debusine copy-artifact --target-workspace SCOPE/WORKSPACE``
one can use queryset filtering to check permissions on individual elements not
related to the current context: ``instance.can_display()`` can be performed on
an arbitrary object for an arbitrary user with
``Model.objects.can_display(user).exists(id=obj.id)``: it does not use caching,
but it is not performed often enough to significantly benefit from it.


Testing individual resources on different scopes/workspaces?
------------------------------------------------------------

I cannot think of any case for testing predicates on individual resources which
do not use the current application context.

Tasks such as choosing writable target for copying a resource to a different
workspaces tend to be satisfied with listing, rather than testing individual
cases.

Note also that listing resources can be used to test individual cases
relatively efficiently, while using testing of individual cases to filter a
long list of resources is likely to be inefficient.

Listing resources mainly uses the current context
-------------------------------------------------

Most cases of listing visible resources are likely to be constrained by the
current scope, to keep UI contents focused on what the user is working on.

So in the common case, using permission predicates for listing resources will
use the current scope, workspace and user.

Listing resources may use arbitrary scope, workspace and user
-------------------------------------------------------------

There are cases when listing visible resources needs to happen with
arbitrary scopes, workspaces and users:

* list all writable workspaces/collections to use as targets to publish an
  artifact

.. todo::

   are there other listing user cases that do not use the current scope,
   workspace, and user?

   Do we need, for example, to list resources for which an arbitrary
   group has a given permission? Other similar things?

Caching and invalidation
------------------------

To avoid the hard problem of cache invalidation, caches are only invalidated at
the end of the request, and therefore group role or membership changes only
come into action on the next request.


Implementation options
======================

Regardless of how testing and filtering are implemented, it is desirable to
keep the implementation of the various flavours of a predicate as close as
possible, to make testing and updating easier, and avoiding as much as possible
that testing and listing go out of sync as code evolves.

Testing individual resources
----------------------------

* ``Model.can_<predicate>(self) -> bool``
* ``@classmethod Model.can_<predicate>(cls, instance) -> bool``
* ``@classmethod Model.<predicate>.test(cls, instance) -> bool``
* ``ModelManager.can_<predicate>(self, instance) -> bool``
* ``ModelManager.<predicate>.test(self, instance) -> bool``
* ``debusine.db.models.<module>.can_<predicate>(instance) -> bool``
* ``debusine.db.models.<module>.<predicate>.test(instance) -> bool``
* ``context.can_<predicate>_<model>(instance) -> bool``

.. todo::

   More options worth considering? Options not worth considering?

Listing resources
-----------------

With explicit context:

* ``@classmethod ModelManager.list_<predicate>(self, parent_resource, user) -> QuerySet``
* ``@classmethod ModelManager.<predicate>(self, parent_resource, user) -> QuerySet``
* ``QuerySet[Model].<predicate>(parent_resource, user) -> QuerySet``

Using current application context:

* ``@classmethod ModelManager.list_<predicate>(self) -> QuerySet``
* ``@classmethod ModelManager.<predicate>(self) -> QuerySet``
* ``QuerySet[Model].<predicate>() -> QuerySet``

Mixed (with the methods without ``_on`` being simple wrappers calling the other
method using the current context):

* ``@classmethod ModelManager.list_<predicate>_on(self, parent_resource, user) -> QuerySet``
* ``@classmethod ModelManager.list_<predicate>(self) -> QuerySet``
* ``@classmethod ModelManager.<predicate>_on(self, parent_resource, user) -> QuerySet``
* ``@classmethod ModelManager.<predicate>(self) -> QuerySet``
* ``QuerySet[Model].<predicate>_on(parent_resource, user) -> QuerySet``
* ``QuerySet[Model].<predicate>() -> QuerySet``
* ``context.<model>_<predicate>() -> QuerySet`` (possibly called on an
  ephemerally set up context)

.. todo::

   More options worth considering? Options not worth considering?


Implementation proposal
=======================

.. note::

   This is a strawman implementation proposal, intended to kickstart a discussion.


Testing of individual resources
-------------------------------

Predicates can only be tested on individual resources using the current
application context.

The application context can be used to cache previous or intermediate data,
such as the roles of the current user in the current scope and workspace, for
the duration of the whole request.

Predicates are tested on the model instances::

    def permission_check(f):
        def wrapper(self) -> bool:
            if context.should_allow_all():
                return True
            return f(self)
        return wrapper


    class Scope(models.Model):
        @permission_check
        def can_display(self) -> bool:
            return True

        @permission_check
        def can_create_workspace(self) -> bool:
            if self != context.scope:
                raise PredicateConsistencyError("scope mismatch")

            scope_roles = self.context.current_scope_roles
            return roles & (self.Roles.OWNER, self.Roles.ADMIN)


    class Workspace(models.Model):
        @permission_check
        def can_display(self) -> bool:
            if self.scope != context.scope:
                raise PredicateConsistencyError("scope mismatch")

            if self.public:
                return True

            scope_roles = self.context.current_scope_roles
            if scope_roles & (Scope.Roles.OWNER, scope.Roles.ADMIN):
                return True

            roles = self.context.current_workspace_roles
            return roles & (
                self.Roles.OWNER,
                self.Roles.ADMIN,
                self.Roles.MAINTAINER,
                self.Roles.DEVELOPER)


    class WorkflowTemplate(models.Model):
        @permission_check
        def can_start(self) -> bool:
            if self.workspace != context.workspace:
                raise PredicateConsistencyError("workspace mismatch")

            scope_roles = self.context.current_scope_roles
            if scope_roles & (Scope.Roles.OWNER, scope.Roles.ADMIN):
                return True

            workspace_roles = self.context.current_workspace_roles
            if roles & (
                    self.Roles.OWNER,
                    self.Roles.ADMIN,
                    self.Roles.MAINTAINER,
                    self.Roles.DEVELOPER):
                return True

            roles = self.get_roles(context.user)
            return roles & (self.Roles.CONTRIBUTOR, self.Roles.ADMIN)


This way the roles of the current user for scope and workspace can be cached on
first access and reused through the request.


Listing resources
-----------------

Listing resources is done through custom QuerySet methods::
    
    def ROLES(user: User, roles: Collection["M.Roles"]) -> Q:
        return Q(roles__users=user, roles__role__in=roles)

    def permission_filter(f):
        def wrapper(self: QuerySet, user: User | None) -> QuerySet:
            if user is None:
                user = context.user
            if user == context.user and context.should_allow_all():
                return self
            return f(self, user)
        return wrapper

    class ScopeQuerySet(models.QuerySet["Scope"]):
        @permission_filter
        def can_display(self) -> "ScopeQuerySet":
            return self

        @permission_filter
        def can_create_workspace(self, user: User) -> "ScopeQuerySet":
            return self.filter(ROLES(user, (self.Roles.OWNER, self.Roles.ADMIN)))


    class ScopeManager(models.Manager["Scope"]):
        def get_queryset(self) -> ScopeQuerySet:
            return ScopeQuerySet(self.model, using=self._db)


    class WorkspaceQuerySet(models.QuerySet["Workspace"]):
        @permission_filter
        def can_display(self, user: User) -> "WorkspaceQuerySet":
            scopes = Scope.objects.filter(ROLES(user, (self.Roles.OWNER, self.Roles.ADMIN)))
            return self.filter(
                Q(scope__in=scopes) |
                Q(public=True) |
                ROLES(user, (
                    self.Roles.OWNER,
                    self.Roles.ADMIN,
                    self.Roles.MAINTAINER,
                    self.Roles.DEVELOPER)))


    class WorkflowTemplateQuerySet(models.QuerySet["WorkflowTemplate"]):
        @permission_filter
        def can_start(self, user: User) -> "WorkflowTemplateQuerySet":
            scopes = Scope.objects.filter(ROLES(user, (self.Roles.OWNER, self.Roles.ADMIN)))
            workspaces = Workspace.objects.filter(ROLES(user, (
                    self.Roles.OWNER,
                    self.Roles.ADMIN,
                    self.Roles.MAINTAINER,
                    self.Roles.DEVELOPER)))
            return self.filter(
                Q(workspace__scope__in=scopes) |
                Q(workspace__in=workspaces) |
                Q(ROLES(user, (self.Roles.CONTRIBUTOR, self.Roles.ADMIN))))

These methods, when used, most of the time will require extra filtering, such as::

    visible_workflows = (
        Workflow.objects.can_display(context.user).filter(scope=context.scope))

    runnable_workflow_templates = (
        WorkflowTemplate.objects.can_start(context.user)
        .filter(workspace=context.workspace))

This can be streamlined with a ``Manager`` method::

    class WorkspaceManager(models.Manager["Workspace"]):
        @property
        def current_objects(self) -> WorkspaceQuerySet:
            return self.get_queryset().filter(scope=context.scope)

or a ``QuerySet`` method::

    class WorkspaceQuerySet(models.QuerySet["Workspace"]):
        def current(self) -> "WorkspaceQuerySet":
            return self.filter(scope=context.scope)

So that the common case becomes::

    visible_workflows = Workflow.current_objects.can_display(context.user)

or::

    visible_workflows = Workflow.objects.current().can_display(context.user)
