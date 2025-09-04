.. artifact:: debian:blhc

Category ``debian:blhc``
========================

* Data:

  * ``source``: name of the source package built, copied from the
    corresponding :artifact:`debian:package-build-log` artifact
  * ``version``: version of the source package built, copied from the
    corresponding :artifact:`debian:package-build-log` artifact
  * ``architecture`` (optional): the architecture that the build is for,
    copied from the corresponding :artifact:`debian:package-build-log`
    artifact

* Files:

  * One blhc output file called ``blhc.txt`` for the corresponding input build log.

* Relationships:

  * relates-to: the corresponding :artifact:`debian:package-build-log` input
    artifact.
