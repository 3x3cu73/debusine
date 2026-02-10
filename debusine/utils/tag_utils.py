# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.
"""Scheduler tag infrastructure."""

import ast
import enum
import re
from collections.abc import Callable, Collection, Generator
from typing import NamedTuple, NoReturn, TypeAlias, cast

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


class DerivationRuleTokenType(enum.StrEnum):
    """Type of tokens in a derivation rule."""

    POPEN = "("
    PCLOSE = ")"
    AND = "and"
    OR = "or"
    NOT = "not"
    TAG = "tag"
    END = "eof"


class DerivationRuleToken(NamedTuple):
    """One token in a derivation rule."""

    ttype: DerivationRuleTokenType
    value: str | None = None


class DerivationRuleResult(NamedTuple):
    """Parsed part of a derivation rule."""

    #: Expression parsed
    expr: ast.expr
    #: Number of tokens consumed
    tokens: int


class DerivationRuleParser:
    """
    Parse a derivation rule into an ast lambda object.

    This parses a simple grammar for boolean expressions on tags::

      expr :=
         TAG
       | NOT expr
       | ( expr )
       | expr AND expr
       | expr OR expr

    Operator precedence is NOT over AND over OR.
    """

    re_token = re.compile(
        r"""
        [()] |
        [A-Za-z0-9:_-]+ |
        \s+
        """,
        re.VERBOSE,
    )

    def __init__(self, rule: str) -> None:
        """Initialize a parser for the given rule."""
        self.rule = rule
        self.tokens = list(self._tokenize())

    def _tokenize(self) -> Generator[DerivationRuleToken]:
        """Tokenize ``self.rule``."""
        pos = 0
        while mo := self.re_token.match(self.rule, pos):
            match mo.group(0):
                case "(":
                    yield DerivationRuleToken(
                        DerivationRuleTokenType.POPEN, None
                    )
                case ")":
                    yield DerivationRuleToken(
                        DerivationRuleTokenType.PCLOSE, None
                    )
                case "and":
                    yield DerivationRuleToken(DerivationRuleTokenType.AND, None)
                case "or":
                    yield DerivationRuleToken(DerivationRuleTokenType.OR, None)
                case "not":
                    yield DerivationRuleToken(DerivationRuleTokenType.NOT, None)
                case _:
                    if not (tag := mo.group(0)).isspace():
                        yield DerivationRuleToken(
                            DerivationRuleTokenType.TAG, tag
                        )
            pos = mo.end(0)

        if pos < len(self.rule):
            raise ValueError(f"Invalid character at position {pos + 1}")

    def token(self, pos: int) -> DerivationRuleToken:
        """
        Get the token an the given position.

        Return the END token when position is past the end of the token list.
        """
        if pos >= len(self.tokens):
            return DerivationRuleToken(DerivationRuleTokenType.END, None)
        return self.tokens[pos]

    def error(self, pos: int, *expected: DerivationRuleTokenType) -> NoReturn:
        """
        Raise a parser error.

        :param pos: position at which an unexpected token was found
        :param expected: list of valid token types for ``pos``
        """
        if len(expected) == 1:
            exp_msg = repr(str(expected[0]))
        else:
            exp_msg = f"one of {", ".join(repr(str(e)) for e in expected)}"
        raise ValueError(
            f"syntax error: found {str(self.token(pos).ttype)!r},"
            f" expected {exp_msg}"
        )

    def expect(self, pos: int, *expected: DerivationRuleTokenType) -> None:
        """Ensure that the token at ``pos`` if of the expected token type."""
        if self.token(pos).ttype not in expected:
            self.error(pos, *expected)

    def _ast_tag(self, tag: str) -> ast.expr:
        """Generate a ``tag in tags`` ast node."""
        return ast.Compare(
            left=ast.Constant(tag, lineno=0, col_offset=0),
            ops=[ast.In()],
            comparators=[
                ast.Name("tags", ctx=ast.Load(), lineno=0, col_offset=0)
            ],
            lineno=0,
            col_offset=0,
        )

    def _ast_bool(
        self, left: ast.expr, op: ast.And | ast.Or, right: ast.expr
    ) -> ast.expr:
        """Generate a ``tag in tags op expr`` ast node."""
        return ast.BoolOp(op, values=[left, right], lineno=0, col_offset=0)

    def _ast_not(self, expr: ast.expr) -> ast.expr:
        """Generate a ``not expr`` ast node."""
        return ast.UnaryOp(ast.Not(), expr, lineno=0, col_offset=0)

    def _parse_sexpr(self, pos: int) -> DerivationRuleResult:
        """
        Parse the sexpr grammar production.

        :param pos: the position of the first token to process
        :returns: expression and number of token consumed
        """
        match self.token(pos):
            case DerivationRuleTokenType.TAG, tag:
                assert tag is not None
                return DerivationRuleResult(self._ast_tag(tag), 1)
            case DerivationRuleTokenType.NOT, None:
                expr, tokens = self._parse_sexpr(pos + 1)
                return DerivationRuleResult(self._ast_not(expr), tokens + 1)
            case DerivationRuleTokenType.POPEN, None:
                expr, tokens = self._parse_expr(pos + 1)
                self.expect(pos + tokens + 1, DerivationRuleTokenType.PCLOSE)
                return DerivationRuleResult(expr, tokens + 2)
            case _:
                self.error(
                    pos,
                    DerivationRuleTokenType.TAG,
                    DerivationRuleTokenType.NOT,
                    DerivationRuleTokenType.POPEN,
                )

    def _parse_expr_rhs(self, lhs: ast.expr, pos: int) -> DerivationRuleResult:
        """Parse the right hand side of an expr rule."""
        match self.token(pos):
            case DerivationRuleTokenType.AND, None:
                expr, tokens = self._parse_and_rhs(lhs, pos + 1)
                return DerivationRuleResult(expr, 1 + tokens)
            case DerivationRuleTokenType.OR, None:
                rhs, rtokens = self._parse_expr(pos + 1)
                return DerivationRuleResult(
                    self._ast_bool(lhs, ast.Or(), rhs),
                    1 + rtokens,
                )
            case (
                DerivationRuleTokenType.PCLOSE | DerivationRuleTokenType.END,
                None,
            ):
                return DerivationRuleResult(lhs, 0)
            case _:
                self.error(
                    pos,
                    DerivationRuleTokenType.AND,
                    DerivationRuleTokenType.OR,
                    DerivationRuleTokenType.PCLOSE,
                    DerivationRuleTokenType.END,
                )

    def _parse_and_rhs(self, lhs: ast.expr, pos: int) -> DerivationRuleResult:
        """Parse the right hand side of an AND expression."""
        sexpr, stokens = self._parse_sexpr(pos)
        and_expr = self._ast_bool(lhs, ast.And(), sexpr)
        expr, tokens = self._parse_expr_rhs(and_expr, pos + stokens)
        return DerivationRuleResult(expr, tokens + stokens)

    def _parse_expr(self, pos: int) -> DerivationRuleResult:
        """
        Parse the expr grammar production.

        :param pos: the position of the first token to process
        :returns: expression and number of token consumed
        """
        sexpr, stokens = self._parse_sexpr(pos)
        expr, tokens = self._parse_expr_rhs(sexpr, pos + stokens)
        return DerivationRuleResult(expr, tokens + stokens)

    def as_expr(self) -> ast.expr:
        """Parse the rule into an ast expression."""
        expr, tokens = self._parse_expr(0)
        assert tokens == len(self.tokens)
        return expr

    def as_function(self, provenance: str) -> Callable[[set[str]], bool]:
        """
        Return the parsed rule as a callable that evaluates tag sets.

        :param provenance: provenance to use for error messages
        """
        expr = self.as_expr()
        lambda_expr = ast.Lambda(
            ast.arguments(
                posonlyargs=[ast.arg(arg="tags", lineno=0, col_offset=0)]
            ),
            body=expr,
            lineno=0,
            col_offset=0,
        )

        rule_func = eval(
            compile(
                ast.Expression(body=lambda_expr),
                f"{provenance} derivation rule",
                mode="eval",
            )
        )
        rule_func.__doc__ = self.rule
        return cast(Callable[[set[str]], bool], rule_func)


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
    re_tag = re.compile(r"")

    def __init__(self, *, provenance: str) -> None:
        """
        Initialize a collection of derivation rules.

        :param provenance: provenance for these derivation rules
        """
        self.provenance = provenance
        self.rules: list[tuple[RuleMatcher, set[str]]] = []

    def add_rule(self, rule: str, tags: set[str]) -> None:
        """
        Add a new rule, and its associated tags.

        :param rule: rule as a boolean expression of tag names, parentheses,
          "and" and "or" operations
        :param tags: tags to add if the rule matches
        """
        parser = DerivationRuleParser(rule)
        rule_func = parser.as_function(self.provenance)
        self.rules.append((rule_func, tags))

    def compute(self, tags: set[str]) -> set[str]:
        """Compute new tags derived from the given tag set."""
        result: set[str] = set()
        for rule_func, new_tags in self.rules:
            if rule_func(tags):
                result.update(new_tags)
        return result
