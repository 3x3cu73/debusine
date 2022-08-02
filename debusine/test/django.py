#  Copyright 2022 The Debusine developers
#  See the AUTHORS file at the top-level directory of this distribution
#
#  This file is part of Debusine. It is subject to the license terms
#  in the LICENSE file found in the top-level directory of this
#  distribution. No part of Debusine, including this file, may be copied,
#  modified, propagated, or distributed except according to the terms
#  contained in the LICENSE file.
"""Common test-helper code involving django usage."""
from debusine.db.models import Token


class DatabaseHelpersMixin:
    """
    Collection of database-related methods to help write unit tests.

    This mixin-class provides different methods to setup various database
    entries using the corresponding Django models.
    """

    def create_token_enabled(self):
        """Return an enabled Token."""
        token = Token.objects.create()
        token.enable()
        return token
