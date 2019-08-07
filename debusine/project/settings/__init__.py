# Copyright 2013-2016 The Debusine Developers
# See the COPYRIGHT file at the top-level directory of this distribution and
# at https://deb.li/DTAuthors
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution and at https://deb.li/DTLicense. No part of Debusine,
# including this file, may be copied, modified, propagated, or distributed
# except according to the terms contained in the LICENSE file.
"""
Debusine settings

The settings are created dynamically by first importing defaults
values from :py:mod:`debusine.project.settings.defaults` and then
values from :py:mod:`debusine.project.settings.local` (or from
:py:mod:`debusine.project.settings.selected` if the latter
has not been created by the administrator). The test suite
is special cased and doesn't use any of those, instead it uses
:py:mod:`debusine.project.settings.test`.
"""

import sys
from .defaults import *          # noqa

if sys.argv[1:2] == ['test']:
    from .test import *          # noqa
else:
    try:
        from .local import *     # noqa
    except ImportError:
        from .selected import *  # noqa

compute_default_settings(globals())  # noqa
