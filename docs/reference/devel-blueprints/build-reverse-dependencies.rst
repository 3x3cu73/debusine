============================
Rebuild Reverse Dependencies
============================

We can build a workflow to automate rebuilding reverse-dependencies in
Debusine.

The field has some complexity to it, so there are several different
approaches we can take:

1. Simple rebuilds, à la ``ratt`` where there is no interdependence between
   rebuilt packages.
2. Multi-stage rebuilds, à la ``ben``, where we have to order builds to
   rebuild an entire tree of packages.

The same workflow API can be used for both approaches, we can start by
implementing the simple rebuild, and add support for multi-stage
rebuilds later.

Multi-Stage rebuild versioning
==============================

We can use promises to achieve the ordering we need in multi-stage
rebuilds.
However, sbuild won't select the rebuilt packages as build-depends of
later builds, unless they are versioned higher than the version in the
archive.

We can increase versions using the ``binnmu`` feature of the sbuild
workflow, but this can not be used to build architecture-independent
binaries.

We could create separate build tasks for each package that has its own
reverse-dependencies, one for the architecture-independent binaries, and
one ``binnmu`` build to use as input to later builds.

Or we could have a flag that enables ``binnmu`` builds, and multi-stage
handling.

Failures
========

Working on a transition usually requires fixing bugs one at a time,
until one gets everything to build.
This means iteratively re-running the failed builds against new fixed
source packages.
And then retrying the things that depended on them.
One could launch a new workflow using the fixed package as input, but
one quickly loses the global state picture if it's spread over many
workflows.

Debusine workflows may not be the best fit for this problem.

Archive binNMUs
===============

The same workflow could be used to perform all the binNMUs necessary to
complete a transition.
It would require the output of the builds to be injected into a debian
suite.

The extra architecture-independent builds wouldn't be necessary, only
the binNMU builds, that could be disabled with a flag.

But the big complexity here would probably be the same failure problem
discussed above.

Analysis and bug filing
=======================

Debusine wouldn't currently be able to provide much help with analysis
of the results and tracking bugs.
This would probably be best handled client side.

Workflow ``build_reverse_dependencies``
=======================================

This workflow schedules builds for all the reverse-build-dependencies of a
package in a suite.

* ``task_data``:

  * ``binary_artifacts`` (:ref:`lookup-multiple`, required): a list of
    ``debian:binary-packages`` or ``debian:upload`` artifacts representing
    the binary packages to rebuild the reverse-dependencies of.
  * ``extra_binary_artifacts`` (:ref:`lookup-multiple`, optional): a list of
    ``debian:binary-packages`` or ``debian:upload`` artifacts that should
    be available for install in the build environments.
  * ``suite_collection`` (:ref:`lookup-single`, required): the
    ``debian:suite`` collection to search for reverse-dependencies
  * ``vendor`` (string, required): the distribution vendor on which to run
    builds
  * ``codename`` (string, required): the distribution codename on which to
    run builds
  * ``backend`` (string, optional): see :ref:`task-sbuild`
  * ``extra_repositories`` (optional): see :ref:`task-sbuild`
  * ``architectures`` (list of strings, optional): if set, only perform
    builds on any of these architecture names
  * ``arch_all_host_architecture`` (string, defaults to ``amd64``): concrete
    architecture on which to run builds for ``Architecture: all`` packages
  * ``packages_allowlist`` (list of strings, optional): restrict builds to
    packages from this list
  * ``packages_denylist`` (list of strings, optional): skip builds of
    packages from this list

The workflow computes dynamic metadata as:

* ``subject``: The source package name of the first result in
  ``binary_artifacts``.

The workflow searches the given suite collection for any source package
where all the following conditions hold:

* the name is not listed in ``packages_denylist``
* the name is listed in ``packages_allowlist`` (only tested if the field
  is present and set)
* it build-depends on a binary package present in ``binary_artifacts``.

It then creates an :ref:`sbuild sub-workflow <workflow-sbuild>`
for each one, with task data as follows:

* ``prefix``: ``{source_artifact.name}_{source_artifact.version}/``
* ``source_artifact``: the source package to build
* ``target_distribution``: ``{vendor}:{codename}``

* ``binary_artifacts``: the binary packages built from that source package
* ``context_artifacts``: ``{binary_artifacts}`` (the binary packages whose
  reverse-dependencies are being tested) plus ``{context_artifacts}`` (any
  other binary packages used to satisfy dependencies of tests)
* ``backend``, ``architectures``, ``arch_all_host_architecture``,
  ``extra_repositories``, ``extra_binary_artifacts``: copied from
  workflow task data parameters of the same names

Any of the lookups in ``binary_artifacts`` or ``extra_binary_artifacts``
may result in :ref:`promises <bare-data-promise>`, and in that case the
workflow adds corresponding dependencies.  Binary promises must include a
``binary_names`` field in their data.

As usual, the workflow as a whole will succeed only if all the sub-workflows
succeed.  Individual results are available in the workflow's internal
collection: for example, a sub-workflow that builds Debusine 0.5.0 on amd64
and arm64 will provide the items ``debusine_0.5.0/autopkgtest-amd64`` and
``debusine_0.5.0/autopkgtest-arm64``.

.. todo::

    We will probably need the ability to control parameters such as
    ``fail_on`` in sub-workflows, but these are often quite
    package-specific.

.. todo::

    This workflow does not currently handle checking for regressions against
    a base reference.
