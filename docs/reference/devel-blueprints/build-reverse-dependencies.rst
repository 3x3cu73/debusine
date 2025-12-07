============================
Rebuild Reverse Dependencies
============================

Part of the QA evaluation of of a package is ensuring that it doesn't
break its reverse-build-dependencies. For libraries, rebuilding the
reverse build dependencies is a useful check of a change to the library.

We can build a workflow to automate rebuilding, and even completely
re-testing reverse-dependencies in Debusine.

There are several different types of rebuild that we do in Debian, we
will not tackle them all at once:

1. Spot check rebuilds for a single package are already handled by the
   :workflow:`Debian pipeline <debian_pipeline>` workflow.
2. Simple direct reverse-dependency rebuild checks (like ``ratt``).
3. Multi-stage reverse-dependency rebuild checks, where each rebuild has
   its own set of reverse-dependencies to check.
4. Full archive survey rebuilds, not triggered by a particular proposed
   change.

This plan addresses issues 2 and 3 above, and lays some groundwork for
issue 4.

Workflow ``build_reverse_dependencies``
=======================================

This workflow schedules builds for all the reverse-build-dependencies of
a set of binary packages.

* ``task_data``:

  * ``prefix`` (string, optional): prefix this string to the item names
    provided in the internal collection
  * ``reference_prefix`` (string, optional unless
    ``enable_regression_tracking`` is set): prefix for the item names
    provided in the internal collection in the corresponding workflow run
    for reference tests

  * ``binary_artifacts`` (:ref:`lookup-multiple`, required): a list of
    :artifact:`debian:binary-package` or :artifact:`debian:upload`
    artifacts representing the binary packages to rebuild the
    reverse-dependencies of.
  * ``binnmu.changelog`` (string, optional): one line of text for the
    Debian changelog entry.
  * ``publish_rebuilds`` (boolean, defaults to False): Publish the built
    binaries to ``suite``.
  * ``suite`` (:ref:`lookup-single`, optional unless
    ``publish_rebuilds`` is enabled): the :collection:`debian:suite`
    collection to publish packages to.
    Also used as an additional APT source in builds.
  * ``qa_suite`` (:ref:`lookup-single`, required): the
    :collection:`debian:suite` collection to search for
    reverse-dependencies.
  * ``vendor`` (string, required): the distribution vendor on which to run
    builds
  * ``codename`` (string, required): the distribution codename on which to
    run builds
  * ``extra_repositories`` (optional): see :task:`Sbuild`

  * ``sbuild_backend`` (string, optional): see :task:`PackageBuild`
  * ``sbuild_environment_variant`` (string, optional): variant of the
    environment to build on, e.g. ``buildd``

  * ``enable_autopkgtest`` (boolean, defaults to True): whether to include
    autopkgtest tasks
  * ``autopkgtest_backend`` (string, optional): see :task:`Autopkgtest`

  * ``enable_lintian`` (boolean, defaults to False): whether to include
    lintian tasks
  * ``lintian_backend`` (string, optional): see :task:`Lintian`
  * ``lintian_fail_on_severity`` (string, optional): see :task:`Lintian`

  * ``enable_piuparts`` (boolean, defaults to True): whether to include
    piuparts tasks
  * ``piuparts_backend`` (string, optional): see :task:`Piuparts`
  * ``piuparts_environment`` (string, optional): the environment to run
    piuparts in

  * ``enable_blhc`` (boolean, defaults to True): whether to include ``blhc``
    tasks for the logs associated to the builds

  * ``enable_debdiff`` (boolean, defaults to False): whether to include
    debdiff tasks for source and binary packages. Compares the supplied source
    package and the binary packages against the packages available in the
    distribution identified by ``qa_suite``.

  * ``publish_replace`` (boolean, defaults to False): if True, replace
    existing similar items, if the target suite allows it

  * ``enable_regression_tracking`` (boolean, defaults to False): configure
    the workflow to detect and display regressions in QA results
  * ``reference_qa_results`` (:ref:`lookup-single`, optional unless
    ``enable_regression_tracking`` or ``update_qa_results`` is True): the
    :collection:`debian:qa-results` collection that contains the reference
    results of QA tasks to use to detect regressions
  * ``regression_tracking_qa_results`` (:ref:`lookup-single`, required if
    ``enable_regression_tracking`` is True): the
    :collection:`debian:qa-results` collection that contains the reference
    results of QA tasks to use to detect regressions
  * ``update_qa_results`` (boolean, defaults to False): when set to True,
    the workflow runs QA tasks and updates the collection passed in
    ``reference_qa_results`` with the results.

  * ``architectures`` (list of strings, optional): if set, only perform
    builds on any of these architecture names
  * ``architectures_allowlist`` (list of strings, optional): if set,
    only run on any of these architecture names; while ``architectures``
    is intended to be supplied by users or passed down from a
    higher-level workflow, this field is intended to be provided via
    :ref:`Task configuration <task-configuration>`.
  * ``architectures_denylist`` (list of strings, optional, either concrete
    architecture names or ``all``): if set, do not run on any of these
    architecture names; this field is intended to be provided via
    :ref:`task-configuration`
  * ``arch_all_build_architecture`` (string, defaults to ``amd64``): concrete
    architecture on which to run tasks for ``Architecture: all`` packages

  * ``packages_allowlist`` (list of strings, optional): restrict builds to
    packages from this list
  * ``packages_denylist`` (list of strings, optional): skip builds of
    packages from this list

The workflow computes dynamic metadata as:

* ``subject``: The source package name of the first input in
  ``binary_artifacts``.

The workflow searches the given suite collection for any source package
where all the following conditions hold:

* the name is not listed in ``packages_denylist``
* the name is listed in ``packages_allowlist`` (only tested if the field
  is present and set)
* it build-depends on a binary package present in ``binary_artifacts``.

It then creates a :workflow:`debian_pipeline` sub-workflow for each one,
with task data as follows:

* ``prefix``: ``{prefix}/{source_artifact.name}_{source_artifact.version}/``
* ``source_artifact``: the source package to build
* ``binnmu.changelog``: ``binnmu.changelog`` falling back to ``"test rebuild"``.

* ``reference_prefix``, ``suite``, ``qa_suite``, ``vendor``, ``codename``,
  ``extra_repositories``, ``sbuild_backend``,
  ``sbuild_environment_variant``, ``enable_autopkgtest``,
  ``autopkgtest_backend``, ``enable_lintian``, ``lintian_backend``,
  ``lintian_fail_on_severity``, ``enable_piuparts``,
  ``piparts_backend``, ``piuparts_environment``, ``enable_blhc``,
  ``enable_debdiff``, ``enable_regression_tracking``,
  ``publish_replace``, ``reference_qa_results``,
  ``regression_tracking_qa_results``, ``update_qa_results``,
  ``architectures``, ``architectures_allowlist``,
  ``architectures_denylist``, ``arch_all_build_architecture``:
  copied from workflow task data parameters of the same names

As usual, the workflow as a whole will succeed only if all the sub-workflows
succeed.

.. todo::

   Figure out how regression tracking will work. We don't want to do any
   builds with uploads or reverse-dependency analysis as part of the
   building the reference data collection.

Pre-requisites in the debian_pipeline workflow
----------------------------------------------

The :workflow:`debian_pipeline` will need to be altered to be able to
run as a sub-workflow and take a ``prefix``.

It will also need to be altered to accept the ``binnmu`` options.

Build logs now become QA artifacts. We will need the workflow to become
able to track builds as regression tracking data.

Extension of the QA workflow
----------------------------

By adding this workflow as an optional child of the :workflow:`qa`
workflow, we can allow a single-stage rebuild to be done with a single
:workflow:`debian_pipeline` run.
A package is built, and all of its reverse-dependencies are re-built and
potentially uploaded into a :collection:`debian:suite`.

A multi-stage rebuild can now be manually run by running this workflow
once for each package with reverse-dependencies, sourcing
build-dependencies from an experiment suite.

We add to the :workflow:`qa` workflow ``task_data``:

* ``build_reverse_dependencies`` (boolean, defaults to False): When
  true, the workflow runs a ``build_reverse_dependencies`` workflow to
  rebuild all of the reverse-dependencies of the tested package
* ``suite`` (Single lookup, optional): Suite to publish any built
  packages to
* ``build_reverse_depnedencies_publish`` (boolean, defaults to False): When
  set, reverse-dependencies will be published.
* ``build_reverse_dependencies_architectures`` (optional, defaults to
  the list of architectures built for, minus ``"all"``): list of
  architectures to build reverse dependencies on

Extension of the debian_pipeline workflow
-----------------------------------------

We add to the :workflow:`debian_pipeline` workflow ``task_data``:

* ``build_reverse_dependencies`` (boolean, defaults to False). When
  true, the workflow runs a ``build_reverse_dependencies`` workflow to
  rebuild all of the reverse-dependencies of the tested package.
* ``build_reverse_depnedencies_publish`` (boolean, defaults to False). When
  set,  lookup, optional). Suite to
  publish any reverse-dependencies that have been built to.
* ``build_reverse_dependencies_architectures`` (optional, defaults to
  the list of architectures built for, minus ``"all"``): list of
  architectures to build reverse dependencies on

Conceivably with this, multi-stage rebuilds could be (badly) handled
entirely through recursive :workflow:`debian_pipeline` workflows.
There would be no build ordering or de-duplication.
Builds would potentially be attempted at multiple points in the tree,
and fail until all of their dependencies were published to the
experiment suite.
Some limits would be necessary to avoid infinite workflows.

Multi-Stage rebuild versioning
==============================

When doing a multi-stage rebuild, we need any package that's going to be
used as a build-dependency to build a binary package with a version
greater than the one in the parent archive.

We currently support binNMUs in the :task:`PackageBuild Task
<PackageBuild>`, that can be used to bump the version, but this only
applies to architecture-dependant binary packages.

Sbuild (since trixie) `supports <https://bugs.debian.org/963756>`_
source-NMUs natively, by relaxing the binNMU restrictions. We can
similarly relax the restrictions in the PackageBuild task.

This will require making the `suffix` optional. Sbuild doesn't support
source-NMUs with custom suffixes.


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

If working in an experimental suite, each bug-fix naturally leads to a
:workflow:`debian_pipeline` run that can rebuild all of the direct
children.

Rejected ideas
==============

Analysis and bug filing
-----------------------

Debusine wouldn't currently be able to provide much help with analysis
of the results and tracking bugs.
This would probably be best handled client side, e.g. with
`collab-qa-tools`_.

References
==========

* Rebuild All The Things! `ratt <https://salsa.debian.org/go-team/packages/ratt>`_
* `mass-rebuild <https://salsa.debian.org/terceiro/mass-rebuild>`_
  (`example report <https://people.debian.org/~kanashiro/debian/ruby3.3/>`_)
  used for Ruby rebuilds.
* Bootstrap/Build Order ToolCHain `botch
  <https://salsa.debian.org/debian-bootstrap-team/botch/-/wikis/home>`_
* `collab-qa-tools <https://salsa.debian.org/lucas/collab-qa-tools>`_
  for reporting rebuild bugs
