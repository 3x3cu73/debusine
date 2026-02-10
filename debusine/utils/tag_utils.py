# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Scheduler tag infrastructure."""

from abc import ABCMeta, abstractmethod
from collections.abc import Collection
from dataclasses import dataclass
from functools import cached_property
from typing import Self, TypeAlias, override

import pyparsing

ProvenanceAllowList: TypeAlias = set[str]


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


class DerivationExpr(metaclass=ABCMeta):
    """A tag derivation rule expression."""

    @abstractmethod
    def eval(self, tags: set[str]) -> bool:
        """Evaluate this expression for a given set of tags."""


@dataclass
class DerivationExprTag(DerivationExpr):
    """An expression checking whether a given tag is present."""

    tag: str

    @classmethod
    def _parse(cls, tokens: pyparsing.ParseResults) -> Self:
        [tag] = tokens
        assert isinstance(tag, str)
        return cls(tag)

    @override
    def eval(self, tags: set[str]) -> bool:
        return self.tag in tags


@dataclass
class DerivationExprNot(DerivationExpr):
    """An expression that negates its argument."""

    arg: DerivationExpr

    @classmethod
    def _parse(cls, tokens: pyparsing.ParseResults) -> Self:
        [[_, arg]] = tokens
        assert isinstance(arg, DerivationExpr)
        return cls(arg)

    @override
    def eval(self, tags: set[str]) -> bool:
        return not self.arg.eval(tags)


@dataclass
class DerivationExprBinOp(DerivationExpr):
    """An expression that combines its arguments with a binary operator."""

    args: list[DerivationExpr]

    @classmethod
    def _parse(cls, tokens: pyparsing.ParseResults) -> Self:
        assert len(tokens) == 1
        args = tokens[0][::2]
        return cls(args)


class DerivationExprAnd(DerivationExprBinOp):
    """An expression that returns the conjunction of its arguments."""

    @override
    def eval(self, tags: set[str]) -> bool:
        return all(arg.eval(tags) for arg in self.args)


class DerivationExprOr(DerivationExprBinOp):
    """An expression that returns the disjunction of its arguments."""

    @override
    def eval(self, tags: set[str]) -> bool:
        return any(arg.eval(tags) for arg in self.args)


class DerivationRuleParser:
    """
    Parse a derivation rule into an expression that can be evaluated.

    This parses a simple grammar for boolean expressions on tags::

      expr :=
         TAG
       | NOT expr
       | ( expr )
       | expr AND expr
       | expr OR expr

    Operator precedence is NOT over AND over OR.
    """

    def __init__(self, rule: str) -> None:
        """Initialize a parser for the given rule."""
        self.rule = rule

    @cached_property
    def _parser(self) -> pyparsing.ParserElement:
        NOT = pyparsing.Keyword("not")
        AND = pyparsing.Keyword("and")
        OR = pyparsing.Keyword("or")
        tag = ~(NOT | AND | OR) + pyparsing.Word(
            pyparsing.alphas + pyparsing.nums + ":_-"
        )
        return pyparsing.infix_notation(
            tag.set_parse_action(DerivationExprTag._parse),
            [
                (NOT, 1, pyparsing.OpAssoc.RIGHT, DerivationExprNot._parse),
                (AND, 2, pyparsing.OpAssoc.LEFT, DerivationExprAnd._parse),
                (OR, 2, pyparsing.OpAssoc.LEFT, DerivationExprOr._parse),
            ],
        )

    def parse(self) -> DerivationExpr:
        """Parse the rule into an expression."""
        [expr] = self._parser.parse_string(self.rule, parse_all=True)
        assert isinstance(expr, DerivationExpr)
        return expr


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

    def __init__(self, *, provenance: str) -> None:
        """
        Initialize a collection of derivation rules.

        :param provenance: provenance for these derivation rules
        """
        self.provenance = provenance
        self.rules: list[tuple[DerivationExpr, set[str]]] = []

    def add_rule(self, rule: str, tags: set[str]) -> None:
        """
        Add a new rule, and its associated tags.

        :param rule: rule as a boolean expression of tag names, parentheses,
          "and" and "or" operations
        :param tags: tags to add if the rule matches
        """
        parser = DerivationRuleParser(rule)
        expr = parser.parse()
        self.rules.append((expr, tags))

    def compute(self, tags: set[str]) -> set[str]:
        """Compute new tags derived from the given tag set."""
        result: set[str] = set()
        for expr, new_tags in self.rules:
            if expr.eval(tags):
                result.update(new_tags)
        return result
