.. _artifact-signing-output:

Category ``debusine:signing-output``
====================================

This artifact contains the output of a :ref:`Sign task <task-sign>`.

* Data:

  * ``purpose``: the purpose of the key used to sign these files: ``uefi``
    or ``openpgp``.
  * ``fingerprint``: the fingerprint of the key used to sign these files
  * ``results``: a list of dictionaries describing signed files, as follows
    (exactly one of ``output_file`` and ``error_message`` must be present):

    * ``file``: name of the file that was signed
    * ``output_file``: name of the file containing the signature
    * ``error_message``: error message resulting from attempting to sign
      the file

* Files:

  * zero or more files containing signatures

* Relationships:

  * ``relates-to``: the :ref:`debusine:signing-key <artifact-signing-key>`
    used for signing, and the corresponding :ref:`debusine:signing-input
    <artifact-signing-input>` artifact
