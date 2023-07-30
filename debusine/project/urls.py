# Copyright 2019, 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""
debusine URL Configuration.

The `urlpatterns` list routes URLs to views. For more information please see:
https://docs.djangoproject.com/en/3.2/topics/http/urls/
"""

from django.contrib import admin
from django.urls import include, path

# from django.conf import settings

# if settings.DEBUG:
#     import debug_toolbar

urlpatterns = [
    path('api/', include('debusine.server.urls.api', namespace='api')),
    path(
        "artifact/",
        include(
            "debusine.server.urls.download_artifacts",
            namespace="download_artifacts",
        ),
    ),
    path(
        "work-request/",
        include(
            "debusine.server.urls.work_requests", namespace="work-requests"
        ),
    ),
    path(
        "workspace/",
        include("debusine.server.urls.workspaces", namespace="workspaces"),
    ),
    path("admin/", admin.site.urls),
    path(
        'api-auth/', include('rest_framework.urls', namespace='rest_framework')
    ),
    path(
        "accounts/", include("debusine.web.urls.accounts", namespace="accounts")
    ),
    path("", include("debusine.web.urls.homepage", namespace="homepage")),
]
