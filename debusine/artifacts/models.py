# Copyright 2019 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Data models for the artifacts application."""

import uuid

from django.contrib.postgres.fields import JSONField
from django.db import models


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

    kind = models.CharField(max_length=200,
                            verbose_name='Type of the artifact')
    name = models.SlugField(max_length=400, default=random_uuid)
    data = JSONField(default=dict, blank=True)
