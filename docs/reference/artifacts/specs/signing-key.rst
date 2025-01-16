.. _artifact-signing-key:

Category ``debusine:signing-key``
=================================

This artifact records the existence of a key in the signing service.  To
avoid expiry, these artifacts should also be added to the collection that
they are intended to be used with; they are therefore valid items in
:ref:`debian:suite-signing-keys <collection-suite-signing-keys>`
collections.

* Data:

  * ``purpose``: the purpose of this key: ``uefi`` or ``openpgp``
  * ``fingerprint``: the fingerprint of this key
  * ``public_key``: the base64-encoded public key

* Files: none

* Relationships: none

.. todo::

   We'll eventually need to deal with removing private keys from the signing
   service when they're no longer referenced by anything in the debusine
   database, but it's not clear exactly what the lifetime rules should be.  See
   https://salsa.debian.org/freexian-team/debusine/-/merge_requests/616#note_497019.
