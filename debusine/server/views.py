# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Views for the server application."""

import logging

from rest_framework import status, views
from rest_framework.response import Response

from debusine.db.models import Token, Worker
from debusine.server.serializers import WorkerRegisterSerializer

logger = logging.getLogger(__name__)


class RegisterView(views.APIView):
    """View used by workers to register to debusine."""

    def post(self, request):
        """Worker registers (sends token and fqdn)"""
        worker_register = WorkerRegisterSerializer(data=request.data)

        if not worker_register.is_valid():
            return Response(
                worker_register.errors, status=status.HTTP_400_BAD_REQUEST
            )

        token_key = worker_register.validated_data['token']
        fqdn = worker_register.validated_data['fqdn']

        token, _ = Token.objects.get_or_create(key=token_key)

        Worker.objects.create_with_fqdn(fqdn, token)

        logger.info('Client registered. Token key: %s', token_key)

        return Response(status=status.HTTP_201_CREATED)
