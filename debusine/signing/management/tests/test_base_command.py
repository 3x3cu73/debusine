# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for DebusineSigningBaseCommand class."""

import signal
from io import StringIO
from unittest import mock

from django.core.management import CommandError
from django.db import connections
from django.db.utils import DatabaseError
from django.test import TestCase, TransactionTestCase

from debusine.signing.management.base_command import DebusineSigningBaseCommand
from debusine.test import TestHelpersMixin


class TestSignalHandlersMixin:
    """Class to set and restore SIGINT and SIGTERM signal handlers."""

    def setUp(self):
        """Initialize object."""
        self.default_sigint_handler = signal.getsignal(signal.SIGINT)
        self.default_sigterm_handler = signal.getsignal(signal.SIGTERM)

    def tearDown(self):
        """Restore signals."""
        signal.signal(signal.SIGINT, self.default_sigint_handler)
        signal.signal(signal.SIGTERM, self.default_sigterm_handler)


class DebusineSigningBaseCommandRunFromArgv(
    TestHelpersMixin, TestSignalHandlersMixin, TransactionTestCase
):
    """
    Tests for the DebusineSigningBaseCommand that use run_from_argv method.

    Django's BaseCommand.run_from_argv calls connections.close_all() . After
    each test it's calling 'connections["default"].connect()' so the
    next test finds the DB connected as expected.
    """

    def setUp(self):
        """Connect to the DB (tests in this class might disconnect from it)."""
        connections['default'].connect()
        super().setUp()

    def test_signal_handlers_sigint_sigterm_setup(self):
        """Test DebusineSigningBaseCommand set SIGINT/SIGTERM handlers."""

        class DebusineSignalSpy(DebusineSigningBaseCommand):
            def handle(self, *args, **kwargs):
                self.sigint_handler = signal.getsignal(signal.SIGINT)
                self.sigterm_handler = signal.getsignal(signal.SIGTERM)

        debusine_command = DebusineSignalSpy()

        # DebusineSigningBaseCommand.__init__ does not change the signal
        # handlers
        self.assertEqual(
            signal.getsignal(signal.SIGINT), self.default_sigint_handler
        )
        self.assertEqual(
            signal.getsignal(signal.SIGTERM), self.default_sigterm_handler
        )

        debusine_command.run_from_argv(["debusine-signing", "test-command"])

        # DebusineSigningBaseCommand.execute() sets the handlers correctly
        # (at the time that DebusineSignalSpy.handle() was called the
        # handlers were correctly set)
        self.assertEqual(
            debusine_command.sigint_handler,
            DebusineSigningBaseCommand._exit_handler,
        )
        self.assertEqual(
            debusine_command.sigterm_handler,
            DebusineSigningBaseCommand._exit_handler,
        )

        # It is a global change
        self.assertEqual(
            signal.getsignal(signal.SIGINT),
            DebusineSigningBaseCommand._exit_handler,
        )
        self.assertEqual(
            signal.getsignal(signal.SIGTERM),
            DebusineSigningBaseCommand._exit_handler,
        )

    def test_exit_handler(self):
        """DebusineSigningBaseCommand.exit_handler() raises SystemExit(3)."""
        with self.assertRaisesSystemExit(3):
            DebusineSigningBaseCommand._exit_handler(None, None)

    @staticmethod
    def run_set_verbosity_value_in_handle(
        verbosity_option: str, verbosity_level: int
    ):
        """
        Run a command and set self.verbosity_value to self.verbosity.

        DebusineSigningBaseCommand.execute() is expected to set self.verbosity
        before "handle()" is called. handle() set verbosity_value to allow
        asserting that self.verbosity was set correctly.
        """

        class SetVerbosityValueInHandle(DebusineSigningBaseCommand):
            def handle(self, *args, **kwargs):
                self.verbosity_value = self.verbosity

        command = SetVerbosityValueInHandle()
        command.run_from_argv(
            [
                "debusine-signing",
                "test-command",
                verbosity_option,
                str(verbosity_level),
            ]
        )
        return command.verbosity_value

    def test_verbosity_long_is_set(self):
        """execute() sets verbosity to --verbosity value."""
        verbosity = 3
        self.assertEqual(
            self.run_set_verbosity_value_in_handle("--verbosity", verbosity),
            verbosity,
        )

    def test_verbosity_short_is_set(self):
        """execute() sets verbosity to -v value."""
        verbosity = 2
        self.assertEqual(
            self.run_set_verbosity_value_in_handle("-v", verbosity), verbosity
        )


class DebusineSigningBaseCommandTests(
    TestHelpersMixin, TestSignalHandlersMixin, TestCase
):
    """Tests for the DebusineSigningBaseCommand."""

    def test_operational_error_is_caught(self):
        """Test that OperationalError raised in execute is dealt with."""
        patch = mock.patch(
            "django.core.management.BaseCommand.execute",
            side_effect=DatabaseError,
        )
        patch.start()
        self.addCleanup(patch.stop)

        err = StringIO()
        command = DebusineSigningBaseCommand(stderr=err)

        with self.assertRaisesRegex(CommandError, "^Database error: ") as exc:
            command.execute(verbosity="1")

        self.assertEqual(exc.exception.returncode, 3)
