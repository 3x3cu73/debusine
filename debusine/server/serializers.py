# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Mapping database models to REST Api support"""

from rest_framework import serializers

from debusine.db.models import WorkRequest


class WorkRequestSerializer(serializers.ModelSerializer):
    """Serializer of a WorkRequest"""

    duration = serializers.SerializerMethodField(
        'get_duration', help_text='Seconds between started_at and completed_at'
    )

    def get_duration(self, obj):
        """Return duration in seconds between started_at and completed_at"""
        if obj.started_at and obj.completed_at:
            return (obj.completed_at - obj.started_at).seconds
        else:
            return None

    class Meta:
        model = WorkRequest
        fields = [
            'id',
            'task_name',
            'created_at',
            'started_at',
            'completed_at',
            'duration',
            'worker',
            'task_name',
            'task_data',
            'state',
            'result',
        ]


class WorkerRegisterSerializer(serializers.Serializer):
    """Serializer for the data when a worker is registering"""

    token = serializers.CharField(max_length=64)
    fqdn = serializers.CharField(max_length=400)


class WorkRequestCompletedSerializer(serializers.ModelSerializer):
    """Serializer for the data when a work request is completed"""

    result = serializers.ChoiceField(choices=WorkRequest.Results)

    class Meta:
        model = WorkRequest
        fields = ['result']
