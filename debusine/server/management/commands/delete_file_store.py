# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine-admin command to delete file stores."""

from typing import Any

from django.core.management import CommandError, CommandParser
from django.db import transaction

from debusine.db.models import FileStore
from debusine.django.management.debusine_base_command import DebusineBaseCommand


class Command(DebusineBaseCommand):
    """Command to delete a file store."""

    help = "Delete a file store."

    def add_arguments(self, parser: CommandParser) -> None:
        """Add CLI arguments for the delete_file_store command."""
        parser.add_argument("name", help="Name")
        parser.add_argument(
            "--force",
            action="store_true",
            help=(
                "Delete the file store even if it still contains files or is "
                "still in any scope"
            ),
        )

    def handle(self, *, name: str, force: bool, **options: Any) -> None:
        """Delete the file store."""
        with transaction.atomic():
            try:
                file_store = FileStore.objects.get(name=name)
            except FileStore.DoesNotExist:
                raise CommandError(
                    f"File store {name!r} does not exist", returncode=3
                )

            if (num_files := file_store.files.count()) and not force:
                raise CommandError(
                    f"File store {name!r} still contains {num_files} files; "
                    f"drain it first",
                    returncode=3,
                )

            if (num_scopes := file_store.scopes.count()) and not force:
                raise CommandError(
                    (
                        f"File store {name!r} is still used by {num_scopes} "
                        f"scopes; use 'debusine-admin scope remove_file_store' "
                        f"first"
                    ),
                    returncode=3,
                )

            file_store.files.clear()
            file_store.scopes.clear()
            file_store.delete()

        raise SystemExit(0)
