# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""DebusineBaseCommand extends BaseCommand with extra functionality."""

from django.core.management import BaseCommand
from django.db.utils import OperationalError


class DebusineBaseCommand(BaseCommand):
    """Extend Django Base Command with functionality used by Debusine"""

    requires_migrations_checks = True

    def execute(self, *args, **options):
        """
        Catch OperationalError and print a friendly message.

        Possible OperationErrors: database not reachable, invalid database
        credentials, etc.
        """
        try:
            super().execute(*args, **options)
        except OperationalError as e:
            self.stderr.write(f"Error connecting to the database: {e}")
            raise SystemExit(3)
