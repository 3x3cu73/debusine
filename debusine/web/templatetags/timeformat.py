# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.


"""Template tag library to render time-related information."""

from datetime import datetime, timedelta

from django import template
from django.utils.timesince import timesince

register = template.Library()


@register.filter
def format_timedelta(delta: timedelta | float) -> str:
    """Format a timedelta value."""
    if isinstance(delta, float):
        delta = timedelta(days=0, seconds=delta)
    dummy_reference = datetime(2001, 1, 1)
    return timesince(dummy_reference, dummy_reference + delta)
