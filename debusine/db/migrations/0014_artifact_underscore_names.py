# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Rename artifacts to use underscores instead of hyphens in key names."""

from functools import partial

from django.db import migrations, models, transaction
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.migrations.state import StateApps


def make_artifact_field_renamer(
    category: str, renames: list[tuple[str, str]]
) -> migrations.RunPython:
    """
    Make a migration operation to rename an artifact field.

    This will be slow if there are many matching artifacts.  Let's hope
    there aren't yet.
    """

    def operation(
        category: str,
        renames: list[tuple[str, str]],
        apps: StateApps,
        schema_editor: BaseDatabaseSchemaEditor,
    ) -> None:
        Artifact = apps.get_model("db", "Artifact")
        while True:
            with transaction.atomic():
                artifacts = Artifact.objects.select_for_update().filter(
                    category=category,
                    data__has_any_keys=[key for key, _ in renames],
                )[:1000]
                if not artifacts:
                    break
                for artifact in artifacts:
                    data = artifact.data.copy()
                    for old_name, new_name in renames:
                        if old_name in data:
                            assert new_name not in data
                            data[new_name] = data.pop(old_name)
                    artifact.data = data
                    artifact.save()

    return migrations.RunPython(
        partial(operation, category, renames),
        reverse_code=partial(
            operation,
            category,
            [(new_name, old_name) for old_name, new_name in renames],
        ),
    )


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("db", "0013_expiration_delay"),
    ]

    operations = [
        make_artifact_field_renamer(
            "debian:upload", [("changes-fields", "changes_fields")]
        ),
        make_artifact_field_renamer(
            "debian:source-package", [("dsc-fields", "dsc_fields")]
        ),
        make_artifact_field_renamer(
            "debian:binary-package",
            [
                ("srcpkg-name", "srcpkg_name"),
                ("srcpkg-version", "srcpkg_version"),
                ("deb-fields", "deb_fields"),
                ("deb-control-files", "deb_control_files"),
            ],
        ),
        make_artifact_field_renamer(
            "debian:binary-packages",
            [
                ("srcpkg-name", "srcpkg_name"),
                ("srcpkg-version", "srcpkg_version"),
            ],
        ),
    ]
