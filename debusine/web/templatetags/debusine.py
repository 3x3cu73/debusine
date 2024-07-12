# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Template tag library to render Debusine UI elements."""

from django import template

from debusine.web.views.base import Widget

register = template.Library()


@register.simple_tag(takes_context=True)
def widget(context, widget: Widget) -> str:
    """Render a UI widget."""
    return widget.render(context)
