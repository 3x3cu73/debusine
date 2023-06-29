# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine Web URL Configuration."""

from django.contrib.auth import views as auth_views
from django.urls import reverse
from django.views.generic import TemplateView


class HomepageView(TemplateView):
    """Class for the homepage view."""

    template_name = "web/homepage.html"


class LoginView(auth_views.LoginView):
    """Class for the login view."""

    def get_success_url(self):
        """Login succeeds: redirect to the homepage."""
        return reverse("homepage")
