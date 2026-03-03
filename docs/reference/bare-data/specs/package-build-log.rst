.. bare-data:: debian:package-build-log

Category ``debian:package-build-log``
=====================================

This bare data item contains information about a package build. It is kept
around for traceability and for diagnostic purposes, including visibility of
scheduled or incomplete builds before a corresponding artifact is created.

* Data:

  * ``source``: name of the source package built
  * ``version``: version of the source package built
  * ``architecture`` (optional): architecture of the package built
  * ``bd_uninstallable`` (optional): reason why the package is not installable
