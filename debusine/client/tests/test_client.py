#  Copyright 2022 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.

"""Unit tests for the debusine client."""

import unittest

from debusine.client.__main__ import main


class DebusineClientTestCase(unittest.TestCase):
    """Unittests for the debusine command line interface"""

    def test_client_without_parameters(self):
        """Test the behaviour of the command without any parameter"""
        main([])


if __name__ == '__main__':
    unittest.main()
