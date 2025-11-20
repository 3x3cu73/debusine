.. artifact:: debian:piuparts

Category ``debian:piuparts``
============================

* Data:

  * ``piuparts_version``: The ``piuparts`` version used for the test.
  * ``binary_packages``: A dictionary mapping binary package names to
    versions, listing the binary packages that were tested.
  * ``architecture``: The architecture of the system where tests have been
    run.
  * ``distribution``: The distribution used in the ``piuparts`` chroot where
    tests have been run (formatted as ``VENDOR:CODENAME``).

* Files:

  * One ``piuparts`` output file called ``piuparts.txt``.

* Relationships:

  * ``relates-to``: each of the :artifact:`debian:binary-package`,
    :artifact:`debian:binary-packages`, or :artifact:`debian:upload`
    artifacts that were tested.
