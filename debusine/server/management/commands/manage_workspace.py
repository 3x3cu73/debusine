# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine-admin command to manage workspaces."""

from django.core.management import CommandError

from debusine.db.models import Workspace
from debusine.server.management.debusine_base_command import DebusineBaseCommand


class Command(DebusineBaseCommand):
    """Command to manage workspaces."""

    help = "Manage workspaces"

    def add_arguments(self, parser):
        """Add CLI arguments for the manage_workspace command."""
        parser.add_argument("name", help="Name to modify")
        public = parser.add_mutually_exclusive_group(required=True)
        public.add_argument("--public", action="store_true")
        public.add_argument("--private", action="store_false", dest="public")

    def handle(self, *args, **options):
        """Manage the workspace."""
        self._change_public(options["name"], options["public"])

    def _change_public(self, name: str, public: bool):
        try:
            workspace = Workspace.objects.get(name=name)
        except Workspace.DoesNotExist:
            raise CommandError(f'Workspace "{name}" not found', returncode=3)

        workspace.public = public
        workspace.save()

        raise SystemExit(0)
