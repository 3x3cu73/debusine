.. _url-redesign-blueprint:

============
URL redesign
============

The structure of Debusine URLs has been so far mainly improvised.

As Debusine matures and more of it takes shape, we can do a round of URL
redesign.


Current URL structure
=====================

This is the current situation after removing
the Django admin and API endpoints::

  /
  /<path>
  /<scope>/accounts/accounts/bind_identity/<name>/
  /<scope>/accounts/accounts/oidc_callback/<name>/
  /<scope>/accounts/login/
  /<scope>/accounts/logout/
  /<scope>/artifact/<int:artifact_id>/
  /<scope>/artifact/<int:artifact_id>/download/
  /<scope>/artifact/<int:artifact_id>/download/<path:path>
  /<scope>/artifact/<int:artifact_id>/file/<int:file_in_artifact_id>/<path:path>
  /<scope>/artifact/<int:artifact_id>/raw/<int:file_in_artifact_id>/<path:path>
  /<scope>/artifact/create/
  /<scope>/task-status/
  /<scope>/user/token/
  /<scope>/user/token/<int:pk>/delete/
  /<scope>/user/token/<int:pk>/edit/
  /<scope>/user/token/create/
  /<scope>/work-request/
  /<scope>/work-request/<int:pk>/
  /<scope>/work-request/<int:pk>/retry/
  /<scope>/work-request/<int:pk>/unblock/
  /<scope>/work-request/create/
  /<scope>/workers/
  /<scope>/workspace/
  /<scope>/workspace/<str:wname>/collection/
  /<scope>/workspace/<str:wname>/collection/<str:ccat>/
  /<scope>/workspace/<str:wname>/collection/<str:ccat>/<str:cname>/
  /<scope>/workspace/<str:wname>/collection/<str:ccat>/<str:cname>/item/<str:iid>/<str:iname>/
  /<scope>/workspace/<str:wname>/collection/<str:ccat>/<str:cname>/search/
  /<scope>/workspace/<str:wname>/view/

Remove ``/workspace/``
======================

We can remove ``/workspace/`` to have a more forge-style URL structure.

See merge request !1269.
  

URLs that should not be scoped
==============================

These URL namespaces should not be scoped:

* ``accounts/*`` (see also #553)
* ``user/*``


URLs that need clarification
============================

work-request/
-------------

This can be split in 3:

* unscoped, as part of ``/task-status/``, to show all work requests for all
  scopes
* under ``/<scopename>/`` with results filtered by scope
* under ``/<scopename>/<workspace_name>/``, with results filtered by workspace


workers/
--------

This needs to be unscoped, and updated to avoid disclosing information not
accessible by the current user.

Instead of hiding workers that process tasks which the user does not have
rights to display, it makes sense to always show all workers, possibly busy
with tasks that cannot be displayed.


task-status/
------------

This can be left unscoped, possibly reviewed to avoid disclosing information
not accessible by the current user.


Other URLs to consider
======================

``/<scope>/artifact/<int:artifact_id>/``
----------------------------------------

This should move to ``/<scope>/<workspace>/artifact/<id>``, which would
simplify its implementation by sharing URL handling with workspace and
collection views, and make sense visually as it shares the same UI components
as the other views that are workspace-scoped.

``/<scope>/artifact/<int:artifact_id>/file/<int:file_in_artifact_id>/<path:path>``
----------------------------------------------------------------------------------

Likewise, move to ``/<scope>/<workspace>/artifact/<id>/file/<file_in_artifact_id>/<path:path>``

``/<scope>/artifact/<int:artifact_id>/raw/<int:file_in_artifact_id>/<path:path>``
---------------------------------------------------------------------------------

Likewise, move to ``/<scope>/<workspace>/artifact/<id>/raw/<file_in_artifact_id>/<path:path>``

``/<scope>/artifact/create/
---------------------------

This should move to ``/<scope>/<workspace>/artifact/create/``: that way it can
only show for workspaces that can be written to, and avoid the complexity to
have a filtered form field to choose a workspace.

``/<scope>/artifact/<int:artifact_id>/download/*``
--------------------------------------------------

This should move to ``/<scope>/<workspace>/artifact/<id>/download/*``

When the worker downloads an artifact, it already queries the API first to get
its download URL, so this can be moved without breaking clients, as long as the
API response is updated: see
``ArtifactSerializerResponse._build_absolute_download_url``.
