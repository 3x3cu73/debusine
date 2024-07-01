# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Template tag library to render quick actions."""

from django import template
from django.db.models import Model
from django.utils.safestring import SafeString

from debusine.web.views.quickactions import QuickAction

register = template.Library()


@register.simple_tag
def quick_actions(obj: Model) -> list[QuickAction]:
    """Return the stored quick actions for the given object."""
    stored = getattr(obj, "_quick_actions", None)
    if stored is None:
        return []
    return stored


@register.simple_tag(takes_context=True)
def render_quick_action(context, action: QuickAction) -> SafeString:
    """Render a quick action."""
    return action.render(context)
