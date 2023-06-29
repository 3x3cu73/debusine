# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine-admin command to create tokens."""

import secrets
import string

from django.contrib.auth import get_user_model
from django.core.management import CommandError
from django.db import IntegrityError

from debusine.server.management.debusine_base_command import DebusineBaseCommand


class Command(DebusineBaseCommand):
    """Command to create a user."""

    help = "Create a new user. Output generated password on the stdout"

    def add_arguments(self, parser):
        """Add CLI arguments for the create_user command."""
        parser.add_argument("username", help="Username")
        parser.add_argument("email", help="Email for the user")

    @staticmethod
    def _generate_password():
        characters = string.ascii_letters + string.digits + string.punctuation
        length = 16
        return "".join(secrets.choice(characters) for i in range(length))

    def handle(self, *args, **options):
        """Create the user."""
        password = self._generate_password()
        try:
            get_user_model().objects.create_user(
                username=options["username"],
                email=options["email"],
                password=password,
            )
        except IntegrityError:
            raise CommandError(
                "A user with this username or email already exists",
                returncode=3,
            )

        self.stdout.write(password)
        raise SystemExit(0)
