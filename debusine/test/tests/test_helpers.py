# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for debusine.tests.TestHelpersMixin"""

import unittest

from debusine.test import TestHelpersMixin


class TestHelpersMixinTests(TestHelpersMixin, unittest.TestCase):
    """Test assertDictContainsSubsetMixin"""

    def test_assert_dict_contains_subset_raises_exception(self):
        """Raise an exception (subset not in dictionary)"""
        expected_message = "{'b': 1} does not contain the subset {'a': 1}"
        with self.assertRaisesRegex(self.failureException, expected_message):
            self.assertDictContainsSubset({'b': 1}, {'a': 1})

    def test_assert_dict_use_error_msg(self):
        """Raise exception using a specific error message"""
        expected_message = 'Missing values'

        with self.assertRaisesRegex(self.failureException, expected_message):
            self.assertDictContainsSubset({}, {'a': 1}, expected_message)

    def test_assert_dict_contains_subset_does_not_raise_exception(self):
        """Do not raise any exception (subset in dictionary)"""
        self.assertDictContainsSubset({'a': 1, 'b': 2}, {'a': 1})

    def test_assert_dict_contains_subset_arg1_not_a_dictionary(self):
        """Raise exception because of wrong type argument 1"""
        expected_message = (
            "'a' is not an instance of <class 'dict'> : "
            "First argument is not a dictionary"
        )
        with self.assertRaisesRegex(self.failureException, expected_message):
            self.assertDictContainsSubset('a', {})

    def test_assert_dict_contains_subset_arg2_not_a_dictionary(self):
        """Raise exception because of wrong type argument 2"""
        expected_message = (
            "'b' is not an instance of <class 'dict'> : "
            "Second argument is not a dictionary"
        )
        with self.assertRaisesRegex(self.failureException, expected_message):
            self.assertDictContainsSubset({}, 'b')
