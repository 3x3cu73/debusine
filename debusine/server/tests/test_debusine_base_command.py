# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for DebusineBaseCommand class."""
from io import StringIO
from unittest import mock

from django.db.utils import OperationalError
from django.test import TestCase

from debusine.server.management.debusine_base_command import DebusineBaseCommand
from debusine.test import TestHelpersMixin


class DebusineCommand(DebusineBaseCommand):
    """Class representing a DebusineCommand."""


class DebusineBaseCommandTests(TestHelpersMixin, TestCase):
    """Tests for the list_tokens command."""

    def test_operational_error_is_caught(self):
        """Test that OperationalError raised in execute is dealt with."""
        patch = mock.patch(
            "django.core.management.BaseCommand.execute",
            side_effect=OperationalError,
        )
        patch.start()
        self.addCleanup(patch.stop)

        err = StringIO()
        command = DebusineCommand(stderr=err)

        with self.assertRaisesSystemExit(3):
            command.execute()

        self.assertIn("Error connecting to the database", err.getvalue())
