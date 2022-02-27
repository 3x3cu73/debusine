# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for debusine.tests.StringIOAutoRewind"""

import unittest

from debusine.test import StringIOAutoRewind


class StringIOAutoRewindTests(unittest.TestCase):
    """Tests for StringIOAutoRewind."""

    def setUp(self):
        """Initialize test"""
        self.stringIO = StringIOAutoRewind()

    def test_read_all(self):
        """Test StringIOAutoRewind.read_all()"""
        text = 'something into the stringIO'
        self.stringIO.write(text)

        self.assertEqual(self.stringIO.read_all(), text)
