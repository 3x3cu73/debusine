# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Scheduler tag infrastructure."""

import re
from collections.abc import Callable, Collection
from typing import TypeAlias

ProvenanceAllowList: TypeAlias = set[str]
RuleMatcher: TypeAlias = Callable[[set[str]], bool]


class ProvenanceRestrictions:
    """Hold a named set of provenance restrictions."""

    def __init__(self, name: str) -> None:
        """Initialize a named set of provenance restrictions."""
        #: Name identifying this set of provenance restrictions
        self.name = name
        #: Allowlists by tag names
        self.exact: dict[str, ProvenanceAllowList] = {}
        #: Allowlists by tag prefixes
        self.prefixes: list[tuple[str, ProvenanceAllowList]] = []

    def add_exact(self, tag: str, allowlist: Collection[str]) -> None:
        """Add a provenance allowlist for a tag."""
        if tag in self.exact:
            raise ValueError(
                f"{self.name}: exact match for tag {tag}"
                " specified multiple times"
            )
        self.exact[tag] = set(allowlist)

    def add_prefix(self, prefix: str, allowlist: Collection[str]) -> None:
        """Add a provenance allowlist for a tag prefix."""
        self.prefixes.append((prefix, set(allowlist)))

    def _check_exact(self, provenance: str, tag: str) -> bool:
        if (allowlist := self.exact.get(tag)) is not None:
            if provenance not in allowlist:
                return False
        return True

    def _check_prefix(self, provenance: str, tag: str) -> bool:
        for prefix, allowlist in self.prefixes:
            if tag.startswith(prefix) and provenance not in allowlist:
                return False
        return True

    def filter_set(self, provenance: str, tags: set[str]) -> set[str]:
        """
        Filter a set of tags according to its provenance.

        All rules are applied, so if a tag matches multiple times, it must be
        from a provenance present in all matching allowlists.
        """
        result: set[str] = set()
        for tag in tags:
            if not self._check_exact(provenance, tag):
                continue
            if not self._check_prefix(provenance, tag):
                continue
            result.add(tag)
        return result


class DerivationRules:
    """
    Collection of derivation rules tracked by provenance.

    When a rule matches a tag set, its associated tags are candidates for being
    added to it.

    Note that when multiple rules are applied, tags added by a rule do not
    count in the input for the next ones. That is: each rule is applied to the
    tag set being matched, without the possible additions of other rules in the
    set.
    """

    re_parens = re.compile(r"([()])")
    re_tag = re.compile(r"[A-Za-z0-9:_-]+")

    def __init__(self, *, provenance: str) -> None:
        """
        Initialize a collection of derivation rules.

        :param provenance: provenance for these derivation rules
        """
        self.provenance = provenance
        self.rules: list[tuple[RuleMatcher, set[str]]] = []

    def _rule_to_pyexpr(self, rule: str) -> str:
        """Rewrite a tag matching rule into an eval-able Python expression."""
        # Add spaces around parentheses, to avoid confusing them with other
        # tokens
        rule1 = self.re_parens.sub(r" \1 ", rule)
        tokens: list[str] = []
        has_tag_matches: bool = False
        for token in rule1.split():
            match token.strip():
                case "(" | ")":
                    tokens.append(token)
                case "and":
                    tokens.append(" and ")
                case "or":
                    tokens.append(" or ")
                case _:
                    has_tag_matches = True
                    if not self.re_tag.fullmatch(token):
                        raise ValueError(
                            f"derivation rule {rule!r}"
                            f" has invalid tag name {token!r}"
                        )
                    tokens.append(f"{token!r} in tags")
        if not has_tag_matches:
            raise ValueError(f"derivation rule {rule!r} has no tag matches")
        return "".join(tokens)

    def add_rule(self, rule: str, tags: set[str]) -> None:
        """
        Add a new rule, and its associated tags.

        :param rule: rule as a boolean expression of tag names, parentheses,
          "and" and "or" operations
        :param tags: tags to add if the rule matches
        """
        rule_py = "lambda tags: " + self._rule_to_pyexpr(rule)
        rule_code = compile(
            rule_py, f"{self.provenance} derivation rule", mode="eval"
        )
        rule_func = eval(rule_code, globals={})
        rule_func.__doc__ = rule_py
        self.rules.append((rule_func, tags))

    def compute(self, tags: set[str]) -> set[str]:
        """Compute new tags derived from the given tag set."""
        result: set[str] = set()
        for rule_func, new_tags in self.rules:
            if rule_func(tags):
                result.update(new_tags)
        return result
