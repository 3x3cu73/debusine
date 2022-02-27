#  Copyright 2022 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.
"""Common test-helper code"""
import io
from unittest.util import safe_repr


class TestHelpersMixin:
    """
    Collection of methods to help write unit tests.

    This mixin-class provides different assert statements that can be handy
    when writing unit tests.
    """

    def assertDictContainsSubset(self, dictionary, subset, msg=None):
        """
        Implement a replacement of deprecated TestCase.assertDictContainsSubset

        Assert that the keys and values of subset is in dictionary.

        The order of the arguments in TestCase.assertDictContainsSubset
        and this implementation differs.
        """
        self.assertIsInstance(
            dictionary, dict, 'First argument is not a dictionary'
        )
        self.assertIsInstance(
            subset, dict, 'Second argument is not a dictionary'
        )

        if dictionary != dictionary | subset:
            msg = self._formatMessage(
                msg,
                '%s does not contain the subset %s'
                % (safe_repr(dictionary), safe_repr(subset)),
            )

            raise self.failureException(msg)


class StringIOAutoRewind(io.StringIO):
    """Add functionality to io.StringIO to facilitate reading the output."""

    def read_all(self, *args, **kwargs):
        """Return all the contents."""
        old_position = self.tell()
        self.seek(0)
        contents = super().read(*args, **kwargs)
        self.seek(old_position)
        return contents
