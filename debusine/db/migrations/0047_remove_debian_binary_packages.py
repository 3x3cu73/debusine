# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Remove any remaining debian:binary-packages artifacts."""

from django.db import migrations
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.migrations.state import StateApps


def remove_artifacts(
    apps: StateApps, schema_editor: BaseDatabaseSchemaEditor
) -> None:
    """Remove any remaining debian:binary-packages artifacts."""
    Artifact = apps.get_model("db", "Artifact")

    Artifact.objects.filter(category="debian:binary-packages").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0046_copy_build_arch_to_tag"),
    ]

    operations = [
        migrations.RunPython(remove_artifacts, migrations.RunPython.noop),
    ]
