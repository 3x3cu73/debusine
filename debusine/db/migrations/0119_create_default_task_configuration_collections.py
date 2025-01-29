# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Data migration to create singleton collections in the default workspace."""

from debusine.artifacts.models import CollectionCategory
from debusine.db.models import DEFAULT_WORKSPACE_NAME
from django.conf import settings
from django.db import migrations
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.migrations.state import StateApps


def create_default_task_configuration_collection(
    apps: StateApps, schema_editor: BaseDatabaseSchemaEditor
) -> None:
    """Create the default task_configuration collection."""
    Workspace = apps.get_model("db", "Workspace")
    Collection = apps.get_model("db", "Collection")
    default_workspace = Workspace.objects.get(
        scope__name=settings.DEBUSINE_DEFAULT_SCOPE, name=DEFAULT_WORKSPACE_NAME
    )
    Collection.objects.create(
        name="default",
        category=CollectionCategory.TASK_CONFIGURATION,
        workspace=default_workspace,
    )


def remove_default_task_configuration_collection(
    apps: StateApps, schema_editor: BaseDatabaseSchemaEditor
) -> None:
    """Remove the default taks_configuration collection."""
    Workspace = apps.get_model("db", "Workspace")
    Collection = apps.get_model("db", "Collection")
    CollectionItemMatchConstraint = apps.get_model(
        'db', 'CollectionItemMatchConstraint'
    )

    # print(
    #     f"Good collection: {Collection._meta.concrete_model=} {id(Collection)=}"
    # )
    # print(
    #     f"Bad collection: {CollectionItemMatchConstraint._meta.fields[-1].related_model=} {id(CollectionItemMatchConstraint._meta.fields[-1].related_model)=}"
    # )
    if id(Collection) != id(
        CollectionItemMatchConstraint._meta.fields[-1].related_model
    ):
        breakpoint()
        raise AssertionError("Inconsistent Django migration state")
    default_workspace = Workspace.objects.get(
        scope__name=settings.DEBUSINE_DEFAULT_SCOPE, name=DEFAULT_WORKSPACE_NAME
    )
    Collection.objects.filter(
        name="default",
        category=CollectionCategory.TASK_CONFIGURATION,
        workspace=default_workspace,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        # ("db", "0103_cascade_deletion_on_role_assignments"),
        ("db", "0118_signing_key_assets"),
    ]

    operations = [
        migrations.RunPython(
            create_default_task_configuration_collection,
            remove_default_task_configuration_collection,
        )
    ]
