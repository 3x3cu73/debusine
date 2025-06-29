# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Test the Debusine extensions to Signon."""

from typing import ClassVar
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.test import RequestFactory, override_settings

from debusine.db.models import Group, Identity, Scope, User
from debusine.server.signon import providers
from debusine.server.signon.debusine import DebusineSignon
from debusine.test.django import TestCase


class TestDebusineSignon(TestCase):
    """Test DebusineSignon."""

    scope: ClassVar[Scope]
    debian_group: ClassVar[Group]
    elts_group: ClassVar[Group]
    identity: ClassVar[Identity]

    @classmethod
    def setUpTestData(cls) -> None:
        """Set up common test data."""
        super().setUpTestData()
        debian_scope = cls.playground.get_or_create_scope("debian")
        freexian_scope = cls.playground.get_or_create_scope("freexian")
        cls.scope = cls.playground.get_default_scope()
        cls.debian_group = cls.playground.create_group(
            name="Debian", scope=debian_scope
        )
        cls.elts_group = cls.playground.create_group(
            name="elts-contributors", scope=freexian_scope
        )
        cls.identity = Identity.objects.create(
            issuer="test",
            subject="test@debian.org",
            claims={
                "name": "Test User",
                "email": "test@debian.org",
                "email_verified": True,
            },
        )

    def setUp(self) -> None:
        """Provide a mock unauthenticated request for tests."""
        super().setUp()
        self.factory = RequestFactory()
        self.request = self.factory.get("/")

    def setup_provider(self, name: str) -> None:
        self.provider = providers.GitlabProvider(
            name=name,
            label=name.capitalize(),
            icon="signon/gitlabian.svg",
            client_id="123client_id",
            client_secret="123client_secret",
            url="https://salsa.debian.org",
            scope=("openid", "profile", "email"),
        )
        self.enterContext(override_settings(SIGNON_PROVIDERS=[self.provider]))
        self.identity.issuer = name
        self.identity.save()

    def test_validate_claims_non_gitlab(self) -> None:
        provider = providers.Provider(name="unknown", label="Unknown")
        self.enterContext(override_settings(SIGNON_PROVIDERS=[provider]))
        signon = DebusineSignon(self.request)
        self.assertEqual(
            signon.validate_claims(provider, self.identity),
            [
                "unsupported validation of logins from 'unknown' provider:"
                " Provider is not supported"
            ],
        )

    def test_validate_claims_email_not_verified(self) -> None:
        self.identity.claims["email_verified"] = False
        self.identity.save()
        self.setup_provider("unknown")
        signon = DebusineSignon(self.request)
        self.assertEqual(
            signon.validate_claims(self.provider, self.identity),
            [f"identity {self.identity} does not have a verified email"],
        )

    def test_validate_claims_unknown_provider(self) -> None:
        self.setup_provider("unknown")
        signon = DebusineSignon(self.request)
        self.assertEqual(
            signon.validate_claims(self.provider, self.identity),
            ["provider 'unknown' is not supported"],
        )

    def test_validate_claims_salsa_not_dd(self) -> None:
        self.setup_provider("salsa")
        signon = DebusineSignon(self.request)
        self.assertEqual(
            signon.validate_claims(self.provider, self.identity),
            ["identity salsa:test@debian.org is not in group 'debian'"],
        )

    def test_validate_claims_salsa_dd(self) -> None:
        self.identity.claims["groups_direct"] = ["debian"]
        self.identity.save()
        self.setup_provider("salsa")
        signon = DebusineSignon(self.request)
        self.assertEqual(
            signon.validate_claims(self.provider, self.identity), []
        )

    def test_validate_claims_gitlab_not_contributor(self) -> None:
        self.setup_provider("gitlab")
        signon = DebusineSignon(self.request)
        self.assertEqual(
            signon.validate_claims(self.provider, self.identity),
            [
                "identity gitlab:test@debian.org is not in group"
                " 'freexian/teams/lts-contributors'"
            ],
        )

    def test_validate_claims__gitlab_contributor(self) -> None:
        self.identity.claims["groups_direct"] = [
            "freexian/teams/lts-contributors"
        ]
        self.identity.save()
        self.setup_provider("gitlab")
        signon = DebusineSignon(self.request)
        self.assertEqual(
            signon.validate_claims(self.provider, self.identity), []
        )

    def test_create_user_unknown_provider(self) -> None:
        provider = providers.Provider(name="unknown", label="Unknown")
        self.enterContext(override_settings(SIGNON_PROVIDERS=[provider]))
        signon = DebusineSignon(self.request)
        user = signon.create_user_from_identity(self.identity)
        assert user is not None
        self.assertQuerySetEqual(user.debusine_groups.all(), [])

    def test_create_user_salsa_not_dd(self) -> None:
        self.setup_provider("salsa")
        signon = DebusineSignon(self.request)
        user = signon.create_user_from_identity(self.identity)
        assert user is not None
        self.assertQuerySetEqual(user.debusine_groups.all(), [])

    def test_create_user_salsa_dd(self) -> None:
        self.identity.claims["groups_direct"] = ["debian"]
        self.identity.save()
        self.setup_provider("salsa")
        signon = DebusineSignon(self.request)
        user = signon.create_user_from_identity(self.identity)
        assert user is not None
        self.assertQuerySetEqual(
            user.debusine_groups.all(), [self.debian_group]
        )

    def test_create_user_gitlab_not_contributor(self) -> None:
        self.setup_provider("gitlab")
        signon = DebusineSignon(self.request)
        user = signon.create_user_from_identity(self.identity)
        assert user is not None
        self.assertQuerySetEqual(user.debusine_groups.all(), [])

    def test_create_user_gitlab_contributor(self) -> None:
        self.identity.claims["groups_direct"] = [
            "freexian/teams/lts-contributors"
        ]
        self.identity.save()
        self.setup_provider("gitlab")
        signon = DebusineSignon(self.request)
        user = signon.create_user_from_identity(self.identity)
        assert user is not None
        self.assertQuerySetEqual(user.debusine_groups.all(), [self.elts_group])

    def test_create_user_no_user(self) -> None:
        """Test when Signon.create_user_from_identity fails."""
        with mock.patch(
            "debusine.server.signon.signon.Signon.create_user_from_identity",
            return_value=None,
        ):
            signon = DebusineSignon(self.request)
            user = signon.create_user_from_identity(self.identity)
        self.assertIsNone(user)

    def test_create_user_no_provider(self) -> None:
        """Test when the identity has no provider."""
        with (
            mock.patch(
                "debusine.server.signon.signon"
                ".Signon.get_provider_for_identity",
                return_value=None,
            ),
        ):
            signon = DebusineSignon(self.request)
            user = signon.create_user_from_identity(self.identity)
        assert user is not None
        self.assertQuerySetEqual(user.debusine_groups.all(), [])

    def test_create_user_unsupported_provider(self) -> None:
        self.setup_provider("unknown")
        signon = DebusineSignon(self.request)
        user = signon.create_user_from_identity(self.identity)
        assert user is not None
        self.assertQuerySetEqual(user.debusine_groups.all(), [])

    def test_create_user_missing_group(self) -> None:
        class _Signon(DebusineSignon):
            def setup_user_from_test(
                self, user: User, identity: Identity  # noqa: U100
            ) -> None:
                self._add_to_group(user, "debusine/missing")

        self.setup_provider("test")
        signon = _Signon(self.request)
        with self.assertRaisesRegex(
            ImproperlyConfigured, "Group 'debusine/missing' not found"
        ):
            signon.create_user_from_identity(self.identity)
