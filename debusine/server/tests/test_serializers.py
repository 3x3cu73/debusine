# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for serializers."""

from datetime import datetime, timezone

from django.test import TestCase
from django.urls import reverse

from rest_framework.exceptions import ErrorDetail

from debusine.db.models import Token, WorkRequest, Worker
from debusine.server.serializers import (
    ArtifactInformationSerializer,
    ArtifactSerializer,
    FileSerializer,
    WorkRequestCompletedSerializer,
    WorkRequestSerializer,
    WorkerRegisterSerializer,
)
from debusine.test import TestHelpersMixin


class WorkRequestSerializerTests(TestHelpersMixin, TestCase):
    """Tests for WorkRequestSerializer."""

    def setUp(self):
        """Initialize test."""
        token = Token.objects.create()

        worker = Worker.objects.create_with_fqdn('worker.lan', token)

        self.work_request = WorkRequest.objects.create(
            started_at=datetime(2022, 2, 20, 15, 19, 1, 158424, timezone.utc),
            completed_at=datetime(2022, 2, 20, 16, 2, 3, 558425, timezone.utc),
            status=WorkRequest.Statuses.COMPLETED,
            result=WorkRequest.Results.SUCCESS,
            worker=worker,
            task_name='sbuild',
            task_data={'arch': 'x64'},
        )

        self.work_request_serializer = WorkRequestSerializer(self.work_request)

    def test_expected_fields(self):
        """Serializer returns the expected fields."""
        self.assertCountEqual(
            self.work_request_serializer.data.keys(),
            {
                'artifacts',
                'completed_at',
                'created_at',
                'duration',
                'id',
                'result',
                'started_at',
                'status',
                'task_data',
                'task_name',
                'worker',
            },
        )

    def test_serialize_include_artifact_ids_created_by_work_request(self):
        """Assert serialized WorkRequest include artifact ids created by it."""
        artifact_1, _ = self.create_artifact(work_request=self.work_request)
        artifact_2, _ = self.create_artifact(work_request=self.work_request)
        serialized = self.work_request_serializer.data
        self.assertEqual(
            serialized["artifacts"], sorted([artifact_1.id, artifact_2.id])
        )

    def assert_is_valid(
        self, data, only_fields, is_valid_expected, errors=None
    ):
        """Validate data using only_fields and expects is_valid_expected."""
        work_request_serializer = WorkRequestSerializer(
            data=data, only_fields=only_fields
        )
        self.assertEqual(work_request_serializer.is_valid(), is_valid_expected)

        if errors is not None:
            self.assertEqual(work_request_serializer.errors, errors)

    def test_validate_only_fields_invalid(self):
        """Use only_fields with an extra field."""
        data = {
            'task_name': 'sbuild',
            'task_data': {'foo': 'bar'},
            'unwanted_field': 'for testing',
            'unwanted_field2': 'for testing',
        }
        errors = {
            'non_field_errors': [
                ErrorDetail(
                    string='Invalid fields: unwanted_field, unwanted_field2',
                    code='invalid',
                )
            ]
        }
        self.assert_is_valid(data, ['task_name', 'task_data'], False, errors)

    def test_validate_only_fields_valid(self):
        """Use only_fields with an extra field in data."""
        data = {'task_name': 'sbuild', 'task_data': {'foo': 'bar'}}
        self.assert_is_valid(data, ['task_name', 'task_data'], True)

    def test_validate_without_only_fields(self):
        """is_valid() return True: not using only_fields."""
        data = {'task_name': 'sbuild'}
        self.assert_is_valid(data, None, True)


class WorkerRegisterSerializerTests(TestCase):
    """Test for WorkerRegisterSerializer class."""

    def test_expected_fields(self):
        """Expected fields are defined in the serializer."""
        worker_register_serializer = WorkerRegisterSerializer()
        data = worker_register_serializer.data

        self.assertCountEqual(data.keys(), {'token', 'fqdn'})


class WorkRequestCompletedSerializerTests(TestCase):
    """Test for WorkRequestCompletedSerializer class."""

    def test_accept_success(self):
        """Serializer accept {"result": "success" }."""
        work_request_completed_serializer = WorkRequestCompletedSerializer(
            data={'result': 'success'}
        )
        self.assertTrue(work_request_completed_serializer.is_valid())
        self.assertEqual(
            work_request_completed_serializer.validated_data['result'],
            'success',
        )

    def test_not_accept_unknown_result(self):
        """Serializer does not accept unrecognised result."""
        work_request_completed_serializer = WorkRequestCompletedSerializer(
            data={'result': 'something'}
        )
        self.assertFalse(work_request_completed_serializer.is_valid())


def serialized_file():
    """Return a file."""
    return {
        "type": "file",
        "size": 3827,
        "checksums": {
            "sha256": "164a3bc86c0fe9a7aa15cfa9156e9be1124aad69e"
            "a757a011be1f1a13502409f",
            "md5": "7d13cb5b2bee07003d2b69ccbd256e65",
        },
    }


class FileSerializerTests(TestCase):
    """Test for FileSerializer class."""

    def test_serializer_with_valid_data(self):
        """Test File serializer (valid data)."""
        data = serialized_file()

        file_serializer = FileSerializer(data=data)

        self.assertTrue(file_serializer.is_valid())
        self.assertEqual(file_serializer.validated_data, data)

    def test_is_valid_false_missing_file_type(self):
        """Test FileSerializer (invalid data, no file_type)."""
        data = serialized_file()

        del data["type"]

        file_serializer = FileSerializer(data=data)

        self.assertFalse(file_serializer.is_valid())

    def test_is_valid_false_invalid_file_type(self):
        """Test FileSerializer (invalid file type)."""
        file = serialized_file()

        file["type"] = "directory"

        file_serializer = FileSerializer(data=file)

        self.assertFalse(file_serializer.is_valid())

    def test_is_valid_false_invalid_file_size(self):
        """Test FileSerializer (size must be positive)."""
        file = serialized_file()

        file["size"] = -10

        file_serializer = FileSerializer(data=file)

        self.assertFalse(file_serializer.is_valid())


class ArtifactSerializerTests(TestCase):
    """Test for ArtifactSerializer class."""

    def test_is_valid_true(self):
        """Test Artifact serializer (valid data)."""
        category = "artifact-test"

        serialized_artifact = {
            "category": category,
            "workspace": "test",
            "work_request": 5,
            "files": {"AUTHORS": serialized_file()},
            "data": {"key1": "value1", "key2": "value2"},
        }

        artifact_serializer = ArtifactSerializer(data=serialized_artifact)
        self.assertTrue(artifact_serializer.is_valid())
        self.assertEqual(
            artifact_serializer.validated_data, serialized_artifact
        )

    def test_is_valid_true_no_work_request(self):
        """Test Artifact serializer (valid data) with no work_request."""
        category = "artifact-test"

        serialized_artifact = {
            "category": category,
            "workspace": "test",
            "files": {"AUTHORS": serialized_file()},
            "data": {"key1": "value1", "key2": "value2"},
        }
        artifact_serializer = ArtifactSerializer(data=serialized_artifact)
        self.assertTrue(artifact_serializer.is_valid())
        self.assertNotIn("work_space", artifact_serializer.validated_data)

    def test_is_valid_true_work_request_is_none(self):
        """Test Artifact serializer (valid data) with work_request=None."""
        category = "artifact-test"

        serialized_artifact = {
            "category": category,
            "workspace": "test",
            "files": {"AUTHORS": serialized_file()},
            "data": {"key1": "value1", "key2": "value2"},
            "work_request": None,
        }
        artifact_serializer = ArtifactSerializer(data=serialized_artifact)
        self.assertTrue(artifact_serializer.is_valid())
        self.assertNotIn("work_space", artifact_serializer.validated_data)


class ArtifactInformationSerializerTests(TestHelpersMixin, TestCase):
    """Tests for the ArtifactInformationSerializer class."""

    def setUp(self):
        """Set up the test."""
        self.artifact, _ = self.create_artifact(
            paths=["README"], create_files=True
        )

    def test_serializer(self):
        """Serializer return correct id and expected fields."""
        artifact_serialized = ArtifactInformationSerializer(self.artifact)

        self.assertEqual(artifact_serialized.data["id"], self.artifact.id)

        self.assertCountEqual(
            artifact_serialized.data.keys(),
            {
                "id",
                "category",
                "workspace",
                "data",
                "created_at",
                "expire_at",
                "download_tar_gz_url",
            },
        )

    def test_download_url(self):
        """Serializer return the expected download_url."""
        base_url = "https://localhost:8080"
        artifact_serialized = ArtifactInformationSerializer(
            self.artifact, base_url=base_url
        )

        self.assertEqual(
            artifact_serialized.data["download_tar_gz_url"],
            base_url
            + reverse("api:artifact", kwargs={"artifact_id": self.artifact.id})
            + "?archive=tar.gz",
        )
