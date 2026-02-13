# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Catalog of known task tags and task tag prefixes."""

from debusine.utils.tag_utils import ProvenanceRestrictions

#: Restrictions applied when adding provided tags
restrictions_when_provided = ProvenanceRestrictions("task-provided")
# There are no restrictions required for the set of tags currently in use

#: Restrictions applied when adding required tags
# Use empty restrictions, since adding required tags is not a security
# sensitive operation, but removing them is
restrictions_when_required = ProvenanceRestrictions("task-required")
