# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Debusine extensions to Signon."""

import logging
import warnings
from typing import Any

import requests
from django.core.exceptions import ImproperlyConfigured
from rest_framework import status

from debusine.db.models import Group, Identity, User
from debusine.server.signon import providers
from debusine.server.signon.signon import Signon

log = logging.getLogger("debusine.server.signon")


class DebusineSignon(Signon):
    """
    Debusine-specific extension to Signon.

    Activate it in django settings with::

        SIGNON_CLASS = "debusine.server.signon.debusine.DebusineSignon"

    You can then set a provider to auto-add users to Debusine groups with::

        SIGNON_PROVIDERS = [
            providers.ProviderClass(
                ...,
                options={
                    "add_to_group": {
                        # Map gitlab group names to Debusine groups
                        "gitlab/group": "scopename/groupname",
                        # Map nm.debian.org statuses to Debusine groups
                        "nm:dm": "scopename/groupname",
                        "nm:dm_ga": "scopename/groupname",
                    },
                }
            )
        ]
    """

    def validate_claims(
        self, provider: providers.Provider, identity: "Identity"
    ) -> list[str]:
        """
        Check if the claims in identity are acceptable.

        :return: a list of error messages, or an empty list if validation passed
        """
        res = []
        if not isinstance(provider, providers.GitlabProvider):
            res.append(
                "unsupported validation of logins from"
                f" {provider.name!r} provider:"
                f" {provider.__class__.__name__} is not supported"
            )
            return res

        # Work only with verified emails
        if not identity.claims.get("email_verified", False):
            res.append(f"identity {identity} does not have a verified email")
            return res

        # Delegate to provider-specific methods
        provider_validator = getattr(
            self, f"validate_claims_{provider.name}", None
        )
        if provider_validator is None:
            res.append(f"provider {provider.name!r} is not supported")
            return res
        res += provider_validator(identity)

        return res

    def fetch_nm_claims(self, salsa_id: int) -> dict[str, Any]:
        """Fetch user information from nm.debian.org."""
        url = f"https://nm.debian.org/api/salsa_status/{salsa_id}"
        with requests.get(url) as r:
            match r.status_code:
                case status.HTTP_200_OK:
                    if nm_status := r.json().get("status"):
                        return {"nm_status": nm_status}
                    log.warning(
                        "%s: user record has no 'status' information", url
                    )
                    return {}
                case status.HTTP_404_NOT_FOUND:
                    log.info("%s: user is not known in nm.debian.org", url)
                    return {}
                case _:
                    log.warning(
                        "%s: cannot fetch user information: %d (%s)",
                        url,
                        r.status_code,
                        r.reason,
                    )
                    return {}

    def validate_claims_salsa(self, identity: Identity) -> list[str]:
        """Validate claims from the salsa provider."""
        res: list[str] = []

        # Call out to nm.debian.org to add claims["nm_status"]
        if nm_claims := self.fetch_nm_claims(int(identity.subject)):
            identity.claims.update(nm_claims)
            identity.save()

        if "debian" in identity.claims.get("groups_direct", ()):
            # Allow if in the Debian group.
            # We could check nm_status here, but checking groups_direct allows
            # creating accounts for DDs even if nm.debian.org is having
            # troubles
            return res
        elif identity.claims.get("nm_status") in ("dm", "dm_ga"):
            # Allow if a DM / DM with guest account
            return res
        else:
            res.append(f"identity {identity} is not DD or DM")
            return res

    def validate_claims_gitlab(self, identity: Identity) -> list[str]:
        """Validate claims from the gitlab provider."""
        res = []

        # Require the Debian group
        if "freexian/teams/lts-contributors" not in identity.claims.get(
            "groups_direct", ()
        ):
            res.append(
                f"identity {identity} is not in group"
                " 'freexian/teams/lts-contributors'"
            )
        return res

    def create_user_from_identity(self, identity: Identity) -> User | None:
        """Allow to auto-add new users to Debusine groups."""
        user = super().create_user_from_identity(identity)
        if user is None:
            return None

        provider = self.get_provider_for_identity(identity)
        if provider is None:
            return user

        if (
            add_to_group := provider.options.get("add_to_group", None)
        ) is not None:
            if not isinstance(add_to_group, dict):
                warnings.warn(
                    "only dict is now supported for 'add_to_group',"
                    " anything else is ignored. Please use a dict"
                    " mapping gitlab groups to debusine groups",
                    DeprecationWarning,
                )
            else:
                gitlab_groups = identity.claims.get("groups_direct", ())
                nm_status = identity.claims.get("nm_status", "")
                for remote_group, debusine_group in add_to_group.items():
                    if remote_group.startswith("nm:"):
                        if nm_status != remote_group[3:]:
                            continue
                    elif remote_group not in gitlab_groups:
                        continue
                    try:
                        group = Group.objects.from_scoped_name(debusine_group)
                    except Group.DoesNotExist:
                        raise ImproperlyConfigured(
                            f"Signon provider {provider.name!r} adds"
                            f" to missing group {debusine_group!r}"
                        )
                    group.users.add(user)

        # Delegate to provider-specific methods
        setup_user = getattr(self, f"setup_user_from_{provider.name}", None)
        if setup_user is not None:
            setup_user(user, identity)

        return user

    # TODO: remove this in favour of add_to_group once the productions'
    # configurations have been updated
    def setup_user_from_salsa(self, user: User, identity: Identity) -> None:
        """Set up users from the salsa provider."""
        if "debian" in identity.claims.get("groups_direct", ()):
            self._add_to_group(user, "debian/Debian")

    # TODO: remove this in favour of add_to_group once the productions'
    # configurations have been updated
    def setup_user_from_gitlab(self, user: User, identity: Identity) -> None:
        """Set up users from the gitlab provider."""
        if "freexian/teams/lts-contributors" in identity.claims.get(
            "groups_direct", ()
        ):
            self._add_to_group(user, "freexian/elts-contributors")

    def _add_to_group(self, user: User, scoped_name: str) -> None:
        try:
            group = Group.objects.from_scoped_name(scoped_name)
        except Group.DoesNotExist:
            raise ImproperlyConfigured(f"Group {scoped_name!r} not found")
        group.users.add(user)
