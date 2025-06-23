# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""A custom Sphinx domain for Debusine-specific items."""

from collections.abc import Generator
from typing import Any

from docutils import nodes
from sphinx import addnodes
from sphinx.application import Sphinx
from sphinx.builders import Builder
from sphinx.directives import ObjectDescription
from sphinx.domains import Domain, ObjType
from sphinx.environment import BuildEnvironment
from sphinx.roles import XRefRole
from sphinx.util import logging
from sphinx.util.nodes import make_refnode

logger = logging.getLogger(__name__)


class ArtifactDirective(ObjectDescription[str]):
    """A custom directive describing an artifact."""

    has_content = True
    required_arguments = 1

    def handle_signature(
        self, sig: str, signode: addnodes.desc_signature  # noqa: U100
    ) -> str:
        """Parse a signature and return a value that identifies the object."""
        signode += addnodes.desc_name(text=sig)
        return sig

    def add_target_and_index(
        self, name: str, sig: str, signode: addnodes.desc_signature
    ) -> None:
        """Add cross-reference IDs and entries to the index."""
        node_id = f"artifact-{name}"
        signode["ids"].append(node_id)
        self.indexnode["entries"].append(
            ("single", f"{name} (artifact category)", node_id, "", None)
        )
        domain = self.env.get_domain("debusine")
        assert isinstance(domain, DebusineDomain)
        domain.add_artifact(sig)


class CollectionDirective(ObjectDescription[str]):
    """A custom directive describing a collection."""

    has_content = True
    required_arguments = 1

    def handle_signature(
        self, sig: str, signode: addnodes.desc_signature  # noqa: U100
    ) -> str:
        """Parse a signature and return a value that identifies the object."""
        signode += addnodes.desc_name(text=sig)
        return sig

    def add_target_and_index(
        self, name: str, sig: str, signode: addnodes.desc_signature
    ) -> None:
        """Add cross-reference IDs and entries to the index."""
        node_id = f"collection-{name}"
        signode["ids"].append(node_id)
        self.indexnode["entries"].append(
            ("single", f"{name} (collection category)", node_id, "", None)
        )
        domain = self.env.get_domain("debusine")
        assert isinstance(domain, DebusineDomain)
        domain.add_collection(sig)


class DebusineDomain(Domain):
    """A domain containing Debusine building blocks."""

    name = "debusine"
    object_types = {
        "artifact": ObjType("artifact", "artifact"),
        "collection": ObjType("collection", "collection"),
    }
    roles = {
        "artifact": XRefRole(innernodeclass=nodes.inline),
        "collection": XRefRole(innernodeclass=nodes.inline),
    }
    directives = {
        "artifact": ArtifactDirective,
        "collection": CollectionDirective,
    }
    initial_data = {
        "objects": {},
    }

    def get_objects(self) -> Generator[tuple[str, str, str, str, str, int]]:
        """Return an iterable of object descriptions."""
        for (typ, name), (docname, node_id) in self.data["objects"].items():
            yield f"{typ}.{name}", name, typ, docname, node_id, 1

    def resolve_xref(
        self,
        env: BuildEnvironment,  # noqa: U100
        fromdocname: str,
        builder: Builder,
        typ: str,
        target: str,
        node: addnodes.pending_xref,
        contnode: nodes.Element,
    ) -> nodes.reference | None:
        """Resolve a pending cross-reference with the given type and target."""
        objtypes = self.objtypes_for_role(typ)
        if not objtypes:
            return None
        for objtype in objtypes:
            result = self.data["objects"].get((objtype, target))
            if result:
                todocname, node_id = result
                return make_refnode(
                    builder,
                    fromdocname,
                    todocname,
                    node_id,
                    contnode,
                    f"{target} {objtype}",
                )
        logger.warning(
            "undefined %s: %r",
            typ,
            target,
            location=node,
            type="ref",
            subtype=node["reftype"],
        )
        return None

    def add_artifact(self, signature: str) -> None:
        """Add a new artifact to the domain."""
        self.data["objects"][("artifact", signature)] = (
            self.env.docname,
            f"artifact-{signature}",
        )

    def add_collection(self, signature: str) -> None:
        """Add a new collection to the domain."""
        self.data["objects"][("collection", signature)] = (
            self.env.docname,
            f"collection-{signature}",
        )


def setup(app: Sphinx) -> dict[str, Any]:
    """Set up the extension."""
    app.add_domain(DebusineDomain)

    return {
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
