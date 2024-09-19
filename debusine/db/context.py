# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Context for database and permission operations."""

from contextvars import ContextVar

from debusine.db.models import Scope, Workspace

#: Current Scope
scope: ContextVar[Scope | None] = ContextVar("scope", default=None)

#: Current Workspace
workspace: ContextVar[Workspace | None] = ContextVar("workspace", default=None)
