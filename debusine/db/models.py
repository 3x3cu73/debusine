# Copyright 2019, 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Data models for the db application."""

import os.path
import secrets
import uuid

from django.core.exceptions import ValidationError
from django.core.validators import (
    MaxLengthValidator,
    MinLengthValidator,
    MinValueValidator,
)
from django.db import models
from django.db.models import JSONField
from django.utils import timezone
from django.utils.text import slugify


def random_uuid():
    """Generate a random UUID and return it as a string."""
    return str(uuid.uuid4())


class Artifact(models.Model):
    """
    Database model of an artifact.

    An artifact is a set of files constituting the output of some process.
    Different artifacts have been output by the same process should share a
    common ``type``.

    An artifact can be associated with arbitrary key-value data used to convey
    some meta-information about the files or about the process that generated
    those files.
    """

    kind = models.CharField(max_length=200, verbose_name='Type of the artifact')
    name = models.SlugField(max_length=400, default=random_uuid)
    data = models.JSONField(default=dict, blank=True)

    def __str__(self):
        """Return the name of the Artifact."""
        return self.name


class File(models.Model):
    """
    Database model of an artifact file.

    A file is always associated to a single artifact.
    """

    class Meta:

        unique_together = ('artifact', 'name')

    artifact = models.ForeignKey(Artifact, on_delete=models.CASCADE)
    name = models.CharField(max_length=400)
    url = models.URLField(max_length=500, blank=True)
    path = models.CharField(max_length=500, blank=True)
    size = models.BigIntegerField(
        null=True, blank=True, validators=[MinValueValidator(0)]
    )

    def clean(self):
        """
        Enforce that we reference a file somewhere.

        Either remotely through the ``url`` field or locally with the ``path``
        field.
        """
        if self.url == "" and self.path == "":
            raise ValidationError(
                'At least one of `url` and `path` must be set.'
            )
        super().clean()

    def save(self, *args, **kwargs):
        """Initialize the ``size`` field when possible."""
        if self.size is None and self.path and os.path.exists(self.path):
            self.size = os.path.getsize(self.path)
        super().save(*args, **kwargs)

    def __str__(self):
        """Return the name of the File."""
        return self.name


class TokenManager(models.Manager):
    """Manager for Token model."""

    def get_tokens(self, owner=None, key=None):
        """
        Return all the tokens filtered by a specific owner and/or token.

        To avoid filtering by owner or token set them to None
        """
        tokens = self.all()

        if owner:
            tokens = tokens.filter(owner=owner)

        if key:
            tokens = tokens.filter(key=key)

        return tokens

    def get_token_or_none(self, token_key):
        """Return the token with @p token_key or None."""
        try:
            return self.get(key=token_key)
        except Token.DoesNotExist:
            return None


class Token(models.Model):
    """
    Database model of a token.

    A token contains a key and other related data. It's used as a shared
    key between debusine server and clients (workers).

    This token model is very similar to rest_framework.authtoken.models.Token.
    The bigger difference is that debusine's token's owner is a CharField,
    the rest_framework owner is a OneToOne foreign key to a user.
    """

    key = models.CharField(
        max_length=64,
        unique=True,
        verbose_name='Hexadecimal key, length is 64 chars',
        validators=[MaxLengthValidator(64), MinLengthValidator(64)],
    )
    owner = models.CharField(
        max_length=150, verbose_name='Owner, for traceability'
    )
    comment = models.CharField(
        max_length=100,
        default='',
        verbose_name='Reason that this token was created',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        """Save the token. If key is empty it generates a key."""
        if not self.key:
            self.key = self._generate_key()
        super().save(*args, **kwargs)

    def __str__(self):
        """Return the key of the Token."""
        return self.key

    @classmethod
    def _generate_key(cls):
        """Create and return a key."""
        return secrets.token_hex(32)

    objects = TokenManager()


class WorkerManager(models.Manager):
    """Manager for Worker model."""

    def connected(self):
        """Return connected workers."""
        return Worker.objects.filter(connected_at__isnull=False)

    def create_with_fqdn(self, fqdn, token):
        """Return a new Worker with its name based on @p fqdn with @p token."""
        name = Worker.generate_unique_name(fqdn)

        return Worker.objects.create(
            name=name, token=token, registered_at=timezone.now()
        )


class Worker(models.Model):
    """Database model of a worker."""

    name = models.SlugField(
        unique=True,
        help_text='Human readable name of the worker based on the FQDN',
    )
    registered_at = models.DateTimeField()
    connected_at = models.DateTimeField(blank=True, null=True)
    token = models.OneToOneField(Token, on_delete=models.PROTECT)
    static_metadata = JSONField(default=dict, blank=True)
    dynamic_metadata = JSONField(default=dict, blank=True)

    @staticmethod
    def generate_unique_name(name):
        """Return a name not used in the database.

        If @p name was not used returns @p name. Else it appends -2, -3, etc.
        """
        name_candidate = name_original = slugify(name.replace('.', '-'))

        i = 1
        while Worker.objects.filter(name=name_candidate).exists():
            i += 1
            name_candidate = '{}-{}'.format(name_original, i)

        return name_candidate

    def mark_disconnected(self):
        """Update and save relevant Worker fields after disconnecting."""
        self.connected_at = None
        self.save()

    def mark_connected(self):
        """Update and save relevant Worker fields after connecting."""
        self.connected_at = timezone.now()
        self.save()

    def connected(self):
        """Return True if the Worker is connected."""
        return self.connected_at is not None

    def __str__(self):
        """Return the name of the Worker."""
        return self.name

    objects = WorkerManager()


class WorkRequest(models.Model):
    """Database model of a request to execute a task."""

    task_name = models.CharField(
        max_length=100,
        verbose_name='Name of the task to execute',
    )
    task_data = JSONField(default=dict, blank=True)

    def __str__(self):
        """Return the name of the WorkRequest."""
        return self.task_name
