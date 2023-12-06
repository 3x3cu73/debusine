# Copyright 2020-2023 Enrico Zini <enrico@debian.org>
# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""
Logic to authenticate a request using signon Providers.

If SIGNON_AUTO_CREATE_USER is set to True, a User is created when external
providers authenticate a valid user with no matching local user.

If SIGNON_AUTO_BIND is set to True, and we are authenticated with an external
identity provider which matches a local user, and we are authenticated also
with other external providers that do not match any local user, auto-associate
the latter identities to the current user.
"""
import functools
import logging
from typing import Iterable, Optional, TYPE_CHECKING, Tuple

import django.http
from django.conf import settings
from django.contrib import auth
from django.contrib.auth import load_backend
from django.core.exceptions import PermissionDenied

from debusine.db.models import Identity

from . import providers
from .auth import SignonAuthBackend
from .utils import split_full_name

if TYPE_CHECKING:  # pragma: no cover
    from django.contrib.auth.models import AbstractUser

log = logging.getLogger("debusine.server.signon")


class Signon:
    """
    Backend used to interact with external authentication providers.

    This is setup by SignonMiddleware as request.signon.

    The constructor needs to be as lightweight as possible, as it is called on
    every request. Everything else is loaded only when needed.
    """

    def __init__(self, request: django.http.HttpRequest):
        """Create a Signon object for a request."""
        self.request = request
        self.providers = getattr(settings, "SIGNON_PROVIDERS", ())

    def status(
        self,
    ) -> Iterable[Tuple[providers.BoundProvider, Optional[Identity]]]:
        """
        Query the status of remote authentication providers.

        :returns: an iterable of ``(bound_provider, identity | None)``
        """
        for provider in self.providers:
            bound = provider.bind(self.request)
            identity = self.identities.get(provider.name)
            yield bound, identity

    @functools.cached_property
    def identities(self) -> dict[str, Identity]:
        """Lazily populate self.identities."""
        return self._compute_identities()

    def logout_identities(self):
        """Deactivate all active external identities."""
        for provider in self.providers:
            bound = provider.bind(self.request)
            bound.logout()
        self._remove_invalid_signon_user()

    def _compute_identities(self) -> dict[str, Identity]:
        """
        Instantiate valid Identity entries for this request.

        Delegate Provider objects with looking up valid Identity objects from
        the current request.
        """
        identities = {}

        for provider in self.providers:
            pk = self.request.session.get(f"signon_identity_{provider.name}")
            if pk is None:
                continue

            try:
                identity = Identity.objects.get(pk=pk, issuer=provider.name)
            except Identity.DoesNotExist:
                # If the session has a broken Identity ID, remove it
                del self.request.session[f"signon_identity_{provider.name}"]
                continue

            identities[provider.name] = identity

        return identities

    def activate_identity(self, identity: Identity, *options: str):
        """Activate the given identity and update authentication accordingly."""
        if self.request.user.is_authenticated:
            if "bind" not in options:
                raise PermissionDenied("user is already logged in")
            # Bind the current user to the identity
            log.info("%s: auto associated to %s", self.request.user, identity)
            identity.user = self.request.user
            identity.save()
        elif identity.user is None:
            if (user := self._auto_create_user(identity)) is not None:
                log.debug("logging in autocreated user %s", user)
                self.request.user = user
                auth.login(
                    self.request,
                    user,
                    backend="debusine.server.signon.auth.SignonAuthBackend",
                )
        else:
            log.debug("logging in user %s", identity.user)
            auth.login(
                self.request,
                identity.user,
                backend="debusine.server.signon.auth.SignonAuthBackend",
            )

        self.request.session[f"signon_identity_{identity.issuer}"] = identity.pk

    def _remove_invalid_signon_user(self):
        """
        Log out an externally authenticated user.

        This is used to invalidate credentials in case a consistency check
        failed between active identities.

        Log out only happens if the user was authenticated via SignonMiddleware
        """
        try:
            stored_backend = load_backend(
                self.request.session.get(auth.BACKEND_SESSION_KEY, '')
            )
        except ImportError:
            # backend failed to load
            auth.logout(self.request)
        else:
            if isinstance(stored_backend, SignonAuthBackend):
                auth.logout(self.request)

    def _auto_create_user(self, identity: Identity) -> Optional["AbstractUser"]:
        """Create a user model from the given identity, and bind it to it."""
        user = self._get_or_create_user_from_identity(identity)
        if user is None:
            return None

        log.info("%s: auto created from identity %s", user, identity)
        identity.user = user
        identity.save()
        log.info("%s: auto bound to identity %s", user, identity)
        return user

    @staticmethod
    def _get_or_create_user_from_identity(
        identity: Identity,
    ) -> Optional["AbstractUser"]:
        """Lookup or create a user from the data in an Identity."""
        # Work only with verified emails
        if not identity.claims.get("email_verified", False):
            log.warning("identity %s does not have a verified email", identity)
            return None

        # Lookup an existing user
        User = auth.get_user_model()
        try:
            return User.objects.get(email=identity.claims["email"])
        except User.DoesNotExist:
            pass

        # Create a new user
        first_name, last_name = split_full_name(identity.claims["name"])
        return User.objects.create_user(
            username=identity.claims["email"],
            first_name=first_name,
            last_name=last_name,
            email=identity.claims["email"],
        )
