# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""UI helpers for scopes."""

from functools import cached_property

from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import SafeString

from debusine.db.models import Scope
from debusine.web.icons import Icons
from debusine.web.views.places import Place
from debusine.web.views.ui.base import UI


class CustomURLPlace(Place):
    """
    Place with a custom URL.

    This subclass tweaks rendering to use images from static files instead of
    bootstrap icons.
    """

    def as_nav(self) -> str:
        """Render as a <nav> link."""
        from django.contrib.staticfiles.storage import staticfiles_storage

        if self.icon is not None:
            url = staticfiles_storage.url(self.icon)
            icon = format_html(
                """<img src="{url}" alt="{title}" height="25" """
                """class="d-inline-block align-text-top"> """,
                url=url,
                title=self.title,
            )
        else:
            icon = SafeString()
        return format_html(
            """<a class="nav-link btn btn-light" href="{url}">"""
            "{icon}{title}</a>",
            url=self.url,
            icon=icon,
            title=self.title,
        )

    def as_page_title(self) -> str:
        """Render as a page title."""
        from django.contrib.staticfiles.storage import staticfiles_storage

        if self.icon is not None:
            url = staticfiles_storage.url(self.icon)
            if self.icon_title is not None:
                icon = format_html(
                    """<img src="{url}" alt="{title}" height="52" """
                    """ class="d-inline-block align-text-top"> """,
                    url=url,
                    title=self.icon_title,
                )
            else:
                icon = format_html(
                    """<img src="{url}" height="52" """
                    """ class="d-inline-block align-text-top"> """,
                    url=url,
                )
        else:
            icon = SafeString()

        return format_html(
            """<h1 class="mb-4">{icon}{title}</h1>""",
            icon=icon,
            title=self.long_title or self.title,
        )


class ScopeUI(UI[Scope]):
    """UI helpers for Scope instances."""

    @cached_property
    def place(self) -> Place:
        """Return a place to show this scope."""
        from debusine.server.scopes import urlconf_scope

        with urlconf_scope(self.instance.name):
            url = reverse(
                "scopes:detail",
            )
        # TODO: scope has an icon attribute which may be set to the appropriate
        # logo. If set, we need a way to generate an <img> tag instead of a
        # <span> one
        if self.instance.icon:
            return CustomURLPlace(
                title=self.instance.name, url=url, icon=self.instance.icon
            )
        else:
            return Place(title=self.instance.name, url=url, icon=Icons.SCOPE)
