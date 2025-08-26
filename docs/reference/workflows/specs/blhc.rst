.. workflow:: blhc

Workflow ``blhc``
====================

This workflow schedules :task:`Blhc` tasks to analyze the logs from builds.
A single :task:`Blhc` is scheduled for each artifact.

* ``task_data``:

  * ``package_build_logs`` (:ref:`lookup-multiple`, required): the
    :artifact:`debian:package-build-log` artifacts to analyze

  * ``extra_flags`` (optional): a list of command-line flags to be passed
    to each scheduled :task:`Blhc` task

  * ``vendor`` (string, required): the distribution vendor, used to build
    ``environment`` for :task:`Blhc`
  * ``codename`` (string, required): the distribution codename, used to
    build ``environment`` for :task:`Blhc`

  * ``arch_all_host_architecture`` (string, defaults to ``amd64``): concrete
    architecture on which to run tasks for binary packages with
    ``Architecture: all``.

The workflow computes dynamic metadata as:

.. dynamic_data::
  :method: debusine.server.workflows.blhc::BlhcWorkflow.build_dynamic_data

The lookup in ``package_build_logs`` may result in :bare-data:`promises
<debusine:promise>`, and in that case the workflow adds corresponding
dependencies.  Promises must include ``source_package_name`` and
``source_package_version`` fields in their data.
