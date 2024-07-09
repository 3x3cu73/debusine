# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.


"""Template tag library to render sidebar elements."""

from django import template

from debusine.web.views.ui_shortcuts import SidebarItem

register = template.Library()


@register.simple_tag(takes_context=True)
def render_sidebar_item(context, item: SidebarItem) -> str:
    """Render a sidebar item."""
    return item.render(context)
