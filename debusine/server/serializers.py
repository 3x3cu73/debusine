# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Mapping database models to REST Api support."""
from django.urls import reverse

from rest_framework import serializers

from debusine.db.models import Artifact, ArtifactRelation, WorkRequest


class WorkRequestSerializer(serializers.ModelSerializer):
    """Serializer of a WorkRequest."""

    artifacts = serializers.SerializerMethodField("artifacts_for_work_request")

    def __init__(self, *args, **kwargs):
        """
        Initialize object.

        :param kwargs['only_fields']: it not None: any field in .data that does
          not will make validate() raise a ValidationError.
        """
        self._only_fields = kwargs.pop('only_fields', None)
        super().__init__(*args, **kwargs)

    def artifacts_for_work_request(
        self, work_request: WorkRequest
    ) -> list[int]:
        """Return list of artifact ids created by this work request."""
        return list(
            work_request.artifact_set.all()
            .order_by("id")
            .values_list("id", flat=True)
        )

    def validate(self, data):
        """
        Add extra validation in the WorkRequestSerializer. Used by .is_valid().

        -if only_fields was passed in the __init__: raise ValidationError
          if the initial data had an unexpected field.
        """
        if self._only_fields is not None:
            fields_in_data = set(self.initial_data.keys())
            wanted_fields = set(self._only_fields)

            if unwanted_fields := (fields_in_data - wanted_fields):
                unwanted_fields = ', '.join(sorted(unwanted_fields))
                raise serializers.ValidationError(
                    f'Invalid fields: {unwanted_fields}'
                )

        return data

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
            'status',
            'result',
            'artifacts',
        ]


class WorkerRegisterSerializer(serializers.Serializer):
    """Serializer for the data when a worker is registering."""

    token = serializers.CharField(max_length=64)
    fqdn = serializers.CharField(max_length=400)


class WorkRequestCompletedSerializer(serializers.ModelSerializer):
    """Serializer for the data when a work request is completed."""

    result = serializers.ChoiceField(choices=WorkRequest.Results)

    class Meta:
        model = WorkRequest
        fields = ['result']


class FileSerializer(serializers.Serializer):
    """Serializer for the File class."""

    size = serializers.IntegerField(min_value=0)
    checksums = serializers.DictField(
        child=serializers.CharField(max_length=255)
    )
    type = serializers.ChoiceField(choices=("file",))


class ArtifactSerializer(serializers.Serializer):
    """Serializer to deserialize the client request to create an artifact."""

    category = serializers.CharField(max_length=255)
    workspace = serializers.CharField(max_length=255)
    files = serializers.DictField(child=FileSerializer())
    data = serializers.DictField()
    work_request = serializers.IntegerField(allow_null=True, required=False)


class ArtifactInformationSerializer(serializers.ModelSerializer):
    """Serializer for when the client retrieve the artifact's information."""

    download_tar_gz_url = serializers.SerializerMethodField(
        "artifact_download_tar_gz_url"
    )

    def __init__(self, *args, **kwargs):
        """Initialize object."""
        self._download_artifact_base_url = kwargs.pop("base_url", None)
        super().__init__(*args, **kwargs)

    def artifact_download_tar_gz_url(self, artifact: Artifact):
        """Return URL to download the artifact in .tar.gz format."""
        if self._download_artifact_base_url is None:
            return None

        path = (
            reverse("api:artifact", kwargs={"artifact_id": artifact.id})
            + "?archive=tar.gz"
        )
        return self._download_artifact_base_url + path

    class Meta:
        model = Artifact
        # files are not returned. By default, Django rest_framework returns
        # the IDs of the files. Probably the file name, size, hash and URL
        # to download the file is a better information to download.
        fields = [
            "id",
            "category",
            "workspace",
            "data",
            "created_at",
            "expire_at",
            "download_tar_gz_url",
        ]


class ArtifactSerializerResponse(serializers.Serializer):
    """Serializer for the response when an artifact got created."""

    id = serializers.IntegerField(min_value=0)
    workspace = serializers.CharField(max_length=255)
    download_tar_gz_url = serializers.URLField()
    files_to_upload = serializers.ListField(
        child=serializers.CharField(max_length=255)
    )


class ArtifactRelationResponseSerializer(serializers.ModelSerializer):
    """Serializer for relations between artifacts."""

    media_type = "application/json"

    class Meta:
        model = ArtifactRelation
        fields = ["id", "artifact", "target", "type"]
