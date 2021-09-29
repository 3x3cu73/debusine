# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Serializers for the server application."""

from rest_framework import serializers


class WorkerRegisterSerializer(serializers.Serializer):
    """Deserialize a request for registering."""

    token = serializers.CharField(max_length=64)
    fqdn = serializers.CharField(max_length=400)
