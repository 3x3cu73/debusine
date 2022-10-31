#  Copyright 2022 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.
"""Utility functions for tests."""


def data_generator(size: int):
    """
    Return a data generator of size bytes.

    Each time generates different data.
    """
    data = ""
    number = 0

    while True:
        data += str(number)
        number += 1

        if len(data) >= size:
            yield data.encode("ascii")[0:size]
            data = ""
