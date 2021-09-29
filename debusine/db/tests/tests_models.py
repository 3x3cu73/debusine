# Copyright 2019 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the artifacts application."""

import os
import tempfile
import uuid

from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from debusine.db.models import Artifact, File, Token, WorkRequest, Worker


class ArtifactTests(TestCase):
    """Unit tests of the ``Artifact`` model."""

    def test_default_values_of_fields(self):
        """Define the fields of the models and test their default values."""
        artifact = Artifact()

        # kind has no default value, but it must be set to be valid
        self.assertEqual(artifact.kind, '')
        artifact.kind = 'sample-type'

        # name is a non-empty string... it defaults to some random UUID.
        self.assertIsInstance(artifact.name, str)
        self.assertNotEqual(artifact.name, '')
        uuid.UUID(artifact.name)  # Ensure it's a valid UUID

        # data is a JSON field defaulting to an empty dict
        self.assertIsInstance(artifact.data, dict)
        self.assertDictEqual(artifact.data, {})

        artifact.clean_fields()
        artifact.save()

    def test_str(self):
        """Artifact.__str__() return the name of the artifact."""
        artifact = Artifact(name='an-artifact')

        self.assertEqual(artifact.__str__(), 'an-artifact')


class FileTests(TestCase):
    """Unit tests of the ``File`` model."""

    @staticmethod
    def get_new_artifact():
        """Return an ``Artifact`` model instance."""
        a = Artifact(kind='sample-type')
        a.save()
        return a

    @classmethod
    def get_sample_file(
        cls,
        artifact=None,
        name='sample.txt',
        url='http://example.net/sample.txt',
        path='',
        size=1234,
    ):
        """Return a valid ``File`` model instance."""
        if artifact is None:
            artifact = cls.get_new_artifact()
        return File(artifact=artifact, name=name, url=url, path=path, size=size)

    def test_default_values_of_fields(self):
        """Define the fields of the model and test their default values."""
        f = File()

        # No artifact assigned by default
        with self.assertRaises(Artifact.DoesNotExist):
            f.artifact
        f.artifact = self.get_new_artifact()

        # name has no default value, but it must be set to be valid
        self.assertEqual(f.name, '')
        f.name = 'sample-file'

        # The content is behind an URL
        self.assertEqual(f.url, '')
        f.url = 'http://example.net/foo.txt'

        # Or behind a local file
        self.assertEqual(f.path, '')
        f.path = '/tmp/foo.txt'

        # But the file has a size
        self.assertIsNone(f.size)

        f.clean_fields()
        f.save()

    def test_url_or_path_must_be_set(self):
        """The model ensures that either the url or the path is non-blank."""
        f = self.get_sample_file()

        f.url = ''
        f.path = ''
        with self.assertRaisesRegex(
            ValidationError, 'At least one of `url` and `path` must be set.'
        ):
            f.full_clean()

        # Only the URL is enough to validate
        f.url = 'http://example.net'
        f.full_clean()

        # Only the path is enough to validate
        f.url = ''
        f.path = '/tmp/foo.txt'
        f.full_clean()

    def test_size_cannot_be_negative(self):
        """The model ensures that the size is always a positive number."""
        f = self.get_sample_file()
        f.size = -1234
        with self.assertRaises(ValidationError):
            f.full_clean()

    def test_size_is_set_on_save_when_path_exists(self):
        """The model's save method initialize the size from the local file."""
        f = self.get_sample_file()
        data = b'hello'

        tf = tempfile.NamedTemporaryFile(delete=False)
        tf.write(data)
        tf.close()

        f.size = None
        f.path = tf.name
        f.save()
        os.unlink(tf.name)

        self.assertEqual(f.size, len(data))

    def test_ensure_artifact_filename_is_unique(self):
        """For each artifact, filename of associated Files must be unique."""
        a = self.get_new_artifact()

        f1 = self.get_sample_file(artifact=a, name='duplicate-name')
        f1.save()
        f2 = self.get_sample_file(artifact=a, name='duplicate-name')

        with self.assertRaises(IntegrityError):
            f2.save()

    def test_artifact_with_multiple_files(self):
        """Each artifact can have multiple files with different names."""
        a = self.get_new_artifact()

        f1 = self.get_sample_file(artifact=a, name='file-1')
        f1.save()
        f2 = self.get_sample_file(artifact=a, name='file-2')
        f2.save()
        f3 = self.get_sample_file(artifact=a, name='file-3')
        f3.save()

    def test_str(self):
        """File.__str__() return the name of the file."""
        artifact = self.get_new_artifact()
        file = self.get_sample_file(artifact=artifact, name='file-1')

        self.assertEqual(file.__str__(), 'file-1')


class TokenTests(TestCase):
    """Unit tests of the ``Token`` model."""

    def test_save(self):
        """The model creates a Token.key on save or keeps it if it existed."""
        token = Token.objects.create(owner='John')

        self.assertIsNotNone(token.id)
        self.assertEqual(len(token.key), 64)

        key = token.key
        token.save()
        self.assertEqual(token.key, key)

    def test_str(self):
        """Test Token.__str__."""
        token = Token.objects.create(owner='John')
        self.assertEqual(token.__str__(), token.key)

    def test_get_token_or_none_found(self):
        """get_token_or_none looks up a token and returns it."""
        token = Token.objects.create(key='some_key')

        self.assertEqual(token, Token.objects.get_token_or_none('some_key'))

    def test_get_token_or_none_not_found(self):
        """get_token_or_none cannot find a token and returns None."""
        self.assertIsNone(Token.objects.get_token_or_none('a_non_existing_key'))


class TokenManagerTests(TestCase):
    """Unit tests for the ``TokenManager`` class."""

    @classmethod
    def setUpTestData(cls):
        """Test data used by all the tests."""
        cls._token_john = Token.objects.create(owner='John')
        cls._token_bev = Token.objects.create(owner='Bev')

    def test_get_tokens_all(self):
        """get_tokens returns all the tokens if no filter is applied."""
        self.assertListEqual(
            list(Token.objects.get_tokens().order_by('owner')),
            [self._token_bev, self._token_john],
        )

    def test_get_tokens_by_owner(self):
        """get_tokens returns the correct tokens when filtering by owner."""
        self.assertListEqual(
            list(Token.objects.get_tokens(owner='John')), [self._token_john]
        )
        self.assertListEqual(
            list(Token.objects.get_tokens(owner='Bev')), [self._token_bev]
        )
        self.assertListEqual(
            list(Token.objects.get_tokens(owner='Someone')), []
        )

    def test_get_tokens_by_key(self):
        """get_tokens returns the correct tokens when filtering by key."""
        self.assertListEqual(
            list(Token.objects.get_tokens(key=self._token_john.key)),
            [self._token_john],
        )
        self.assertListEqual(
            list(Token.objects.get_tokens(key='non-existing-key')), []
        )

    def test_get_tokens_by_key_owner_empty(self):
        """
        get_tokens returns nothing if using a key and owner of different keys.

        Key for the key parameter or owner for the owner parameter exist
        but are for different tokens.
        """
        self.assertListEqual(
            list(
                Token.objects.get_tokens(
                    key=self._token_john.key, owner=self._token_bev.owner
                )
            ),
            [],
        )


class WorkerManagerTests(TestCase):
    """Tests for the WorkerManager."""

    def test_connected(self):
        """WorkerManager.connected() return the connected Workers."""
        worker_connected = Worker.objects.create(
            name='connected-worker',
            registered_at=timezone.now(),
            connected_at=timezone.now(),
            token=Token.objects.create(),
        )

        Worker.objects.create(
            name='not-connected-worker',
            registered_at=timezone.now(),
            token=Token.objects.create(),
        )

        self.assertListEqual(
            list(Worker.objects.connected()), [worker_connected]
        )

    def test_create_with_fqdn_new_fqdn(self):
        """WorkerManager.create_with_fqdn() return a worker."""
        token = Token.objects.create()
        worker = Worker.objects.create_with_fqdn(
            'a-new-and-unique-name', token=token
        )

        self.assertEqual(worker.name, 'a-new-and-unique-name')
        self.assertEqual(worker.token, token)
        self.assertIsNotNone(worker.pk)

    def test_create_with_fqdn_duplicate_fqdn(self):
        """WorkerManager.create_with_fqdn() return a worker.

        The name ends with -2 because 'connected-worker' is already used.
        """
        Worker.objects.create_with_fqdn(
            'connected-worker', token=Token.objects.create()
        )

        token = Token.objects.create()
        worker = Worker.objects.create_with_fqdn(
            'connected-worker', token=token
        )

        self.assertEqual(worker.name, 'connected-worker-2')
        self.assertEqual(worker.token, token)
        self.assertIsNotNone(worker.pk)


class WorkerTests(TestCase):
    """Tests for the Worker model."""

    @classmethod
    def setUpTestData(cls):
        """Set up the Worker for the tests."""
        cls._worker = Worker.objects.create(
            name='computer.lan',
            registered_at=timezone.now(),
            token=Token.objects.create(),
        )

    def test_mark_connected(self):
        """Test mark_connect method."""
        time_before = timezone.now()
        self.assertIsNone(self._worker.connected_at)

        self._worker.mark_connected()

        self.assertGreaterEqual(self._worker.connected_at, time_before)
        self.assertLessEqual(self._worker.connected_at, timezone.now())

    def test_mark_disconnected(self):
        """Test mark_disconnected method."""
        self._worker.mark_connected()

        self.assertTrue(self._worker.connected())
        self._worker.mark_disconnected()

        self.assertFalse(self._worker.connected())
        self.assertIsNone(self._worker.connected_at)

    def test_connected(self):
        """Test connected method."""
        self.assertFalse(self._worker.connected())

        self._worker.connected_at = timezone.now()

        self.assertTrue(self._worker.connected())

    def test_str(self):
        """Test WorkerTests.__str__."""
        self.assertEqual(self._worker.__str__(), 'computer.lan')


class WorkRequestTest(TestCase):
    """Tests for the WorkRequest class."""

    def test_str(self):
        """Test WorkerRequest.__str__ return WorkRequest.task_name."""
        work_request = WorkRequest.objects.create(task_name='request-01')

        self.assertEqual(work_request.__str__(), 'request-01')
