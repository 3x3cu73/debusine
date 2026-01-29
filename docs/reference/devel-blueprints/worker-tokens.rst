========================
Restricted worker tokens
========================

Currently workers have long-lived (lifetime) tokens used for every HTTP
request that the worker needs to make to the server. These tokens have
wide privileges that are not directly related to the work that the
worker is currently doing.

Users should be able to bring their own workers to Debusine, but this
should not grant the worker-owner any additional powers over the
Debusine server.

To resolve this, we will use the worker's token as an HMAC key to
sign a short-lived work-request-scoped token.

Worker API Actions
==================

Workers need to be able to communicate with the server to:

* Initially register a token (HTTP POST).
  This can include a pre-approved activation token, or it will wait for
  manual approval.
* Connect to the worker websocket.
* Request a next work request.
* Update dynamic metadata.
* In a work request context:

  * Fetch input artifacts.
  * Upload output artifacts.
  * Mark the work request as completed and return statistics.

Only the final steps here are work request scoped. The steps above these
all need to be authenticated with an un-scoped token.

Token format
============

The standard in this space is JWT, but it is a lot more complex than we
need. Our needs are simple enough that a bespoke token format is
reasonable to use. That said, we want to design some extensibility in,
so that we don't have to reinvent the format from scratch later on.

We propose simple clear-text ASCII token:

.. code-block:: unixconfig

    version:identifier:restrictions:digest

Each part (except the digest) uses ``key=value`` syntax. The
restrictions section is variable length. e.g.

.. code-block:: unixconfig

    v=0:worker=foo:work_request=12:timestamp=1750000000:HMAC-DIGEST

The same format could be used for an un-scoped request:

.. code-block:: unixconfig

    v=0:worker=foo:timestamp=1750000000:HMAC-DIGEST

This token can be used in the same ``Token`` header as the current
hex-string token. It can be easily identified by starting with ``v=``,
as neither ``v`` or ``=`` ever appear in hex.

Identifiers
-----------

Initially we'd only need to support the ``worker`` identifier, but this
could be extended to authenticate user API actions too, e.g.:

The worker needs to be able to know the name that the server knows it
by. When the worker registers, it supplies its hostname as a name. But
the server can append a numeric suffix to it, if this name is already in
use. We will need to remove this feature.

The same format could be used to authenticate user API actions:

.. code-block:: unixconfig

    v=0:user=stefanor:timestamp=1750000000:HMAC-DIGEST

.. note::

    We could use token IDs instead of worker names in the token body. This
    avoids the server needing to pass the name to the worker or startup.
    And avoids iterating across all active tokens for a named worker /
    user.

    However, this would either need to expose the database PK to the
    worker, or issue a new opaque ``token_id`` on token registration.

Restrictions
------------

Initially we'd only need to support 2 restrictions:

* ``timestamp``: The time that the token was issued at. The server can
  decide when to stop accepting it.
* ``work_request``: The ID of the work request that the worker is
  executing.

.. note::

    We could use ``expire_at`` instead of (or in addition to)
    ``timestamp`` to permit arbitrary expiry of tokens. This risks the
    issuance of very-long-lived tokens.

.. note::

   We could include ``scope`` and ``workspace``, but these don't seem to
   have a strong use case.

.. node::

   We could have an ``action=connect`` or ``URL=...`` restriction to
   limit the re-usability of a token.

HMAC Digest
-----------

The digest is computed over the full body of the token before the
``:digest``.

The hex-digest of the SHA256-sum of the worker's token is used to as the
HMAC key. The server only stores the SHA256-sum of the worker's token,
so we are forced to hash the token too.

.. note::

   We could migrate to a v2 token which is stored in plaintext in the
   server's database.

Server validation
=================

Validating these tokens is a little more involved than the current
opaque tokens:

1. Extract the identifier from the token.
2. Look up all valid Tokens in the database for this identifier.

   1. For each Token: Verify the HMAC. If it verifies, we found the token.

3. Fully parse the token (could be done at step 1, the format is simple
   enough)
4. Evaluate timestamp restrictions. Impose a limit.
5. Evaluate work request restrictions. Ensure the worker is executing
   the specified work request, and it is not yet completed. Record this
   on the request.
6. In the request handling, ensure that the request relates to this work
   request. e.g. artifact present in ``Task.get_input_artifacts_ids()``.
   This is significantly more complex than the current
   ``permission_classes = [IsWorkerAuthenticated]``.

.. note::

   We could implement these restrictions with our current tokens.

Backwards-compatibility
=======================

Our current deployments of Debusine use cloud-workers that run the
latest daily build of Debusine. They will not work until we upgrade the
server to a build that generates these tokens.

Risks
=====

This proposal makes some improvements and also results in some new
risks:

* Any disclosure of a token is now only a risk until its expiry.
* Any disclosure of a work request restricted token is only a risk until
  work request completion, and the token has limited access.
* A leak of the Token table in the database now allows the generation of
  valid tokens, where previously it could only be used to validate
  tokens.

Other potential approaches
==========================

* Create an (HMAC) token v2 that we use for *everything* (users and
  workers). Store the bare key, rather than the SHA256 hash.
* Public key cryptography.
