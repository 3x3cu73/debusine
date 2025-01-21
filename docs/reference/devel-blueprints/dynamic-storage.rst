=============================
Dynamic cloud storage scaling
=============================

Requirements
============

To support larger volumes of data, debusine needs to be able to dynamically
scale its storage beyond a local file system on a single server.  Local
storage is still useful as the initial destination for uploads to debusine,
and potentially for hot data (since public clouds typically charge for
outbound data transfer), but it is too limiting to be the only option
available.

Workspaces currently have "default" and "other" file stores, but this system
is only partially implemented: in most cases debusine only consults the
default file store.  Incoming uploads should still go to the default file
store, but it should be possible to serve a file from any store, with some
appropriate policies for which one to select.  Additionally, the current
system was designed before scopes existed, and it seems unnecessarily fiddly
to configure file stores at the workspace level; this should move to the
scope level instead.

Administrators should be able to set policies for which file stores to use
at the scope level, with tools for copying and/or moving data between local
and remote stores.  In particular, they need a tool to ensure that all data
from a remote store also exists in a local store, in order to be able to
shut down a cloud account.

Uploading files to remote stores should be handled asynchronously, using a
periodic job.

Expected changes
================

* Move ``Workspace.default_file_store``, ``Workspace.other_file_stores``,
  and ``Workspace.file_stores`` to ``Scope``.  The data migration fails if
  there are workspaces in a scope with different file stores; the
  administrator will have to resolve that manually.  Move the
  ``--default-file-store`` option from ``debusine-admin manage_workspace``
  to a new ``debusine-admin scope manage`` command.

* Add options to ``debusine-admin scope manage`` to allow modifying the set
  of other file stores for a scope.

* In non-test code that reads file contents
  (``debusine.server.tar.TarArtifact``,
  ``debusine.server.tasks.package_upload.PackageUpload``,
  ``debusine.web.views.files.FileDownloadMixin``,
  ``debusine.web.views.files.FileWidget``,
  ``debusine.web.views.lintian.LintianView``), use
  ``Scope.file_stores(file).first()`` or equivalent rather than
  ``Scope.default_file_store``.

* In ``debusine-admin monthly_cleanup``, handle files that do not have a
  local path.

* Rename ``debusine-admin delete_expired`` to ``debusine-admin
  maintain_storage``, in preparation for it becoming a more general storage
  maintenance job.

* Add ``Scope.file_store_policies`` as a Pydantic-modelled JSON object, and
  extend ``debusine-admin scope manage`` to be able to change it.  The
  top-level keys are file store names.  Under those, it initially has the
  following items:

  * ``priority``: An integer specifying the priority of this store for the
    purpose of serving files to clients; stores with a higher priority will
    be selected in preference to stores with a lower priority.  If none of
    the stores containing a given file have a priority set, then the scope's
    default file store is used if possible, and otherwise any of the scope's
    other file stores will do.

  * ``populate``: If True, the storage maintenance job ensures that this
    store has a copy of all files in the scope.

  * ``drain``: If True, the storage maintenance job ensures that some other
    store in the same scope has a copy of all files in this scope, copying
    to the default file store as needed.

  * ``read_only``: If True, debusine will not add new files to this store.
    Use this in combination with ``drain: True`` to prepare for removing the
    file store.

  * ``write_only``: If True, debusine will not read files from this store.
    This is suitable for provider storage classes that are designed for
    long-term archival rather than routine retrieval, such as S3 Glacier
    Deep Archive.

* Implement the ``priority`` policy in ``Scope.file_stores``.

* Update ``debusine-admin maintain_storage`` to copy files in a scope to
  stores as needed to satisfy the ``populate`` and ``drain`` policies.

* Add a ``debusine-admin scope show`` command, showing data including a
  brief tabular representation of the contents of the scope's file stores.
  A file store with no files has either never been populated or has been
  drained, and can safely be removed.

* Add a ``debusine-admin delete_file_store`` command, mirroring the existing
  ``debusine-admin create_file_store``.  It must refuse to delete a file
  store that still contains files (unless ``--force`` is used), and suggest
  that the store be drained first.

* Implement an Amazon S3 file store, with configuration holding the
  necessary API keys.  ``get_url`` should be implemented using a `presigned
  URL
  <https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html>`__
  with a short expiration time, e.g. using `boto3
  <https://boto3.amazonaws.com/v1/documentation/api/latest/guide/s3-presigned-urls.html>`__.
