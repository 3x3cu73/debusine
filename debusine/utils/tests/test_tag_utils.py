# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for scheduler tags backend functions."""

import ast
import re
from unittest import TestCase

from debusine.utils.tag_utils import (
    DerivationRuleParser,
    DerivationRuleToken,
    DerivationRuleTokenType,
    DerivationRules,
    ProvenanceRestrictions,
)


class ProvenanceRestrictionsTests(TestCase):
    """Tests for :py:class:`ProvenanceRestrictions`."""

    def test_name(self) -> None:
        r = ProvenanceRestrictions("foo")
        self.assertEqual(r.name, "foo")

    def test_add_exact(self) -> None:
        r = ProvenanceRestrictions("foo")
        r.add_exact("foo", ["bar"])
        r.add_exact("wibble", {"wobble"})
        self.assertEqual(
            r.exact,
            {
                "foo": {"bar"},
                "wibble": {"wobble"},
            },
        )
        self.assertEqual(r.prefixes, [])

    def test_add_exact_twice(self) -> None:
        r = ProvenanceRestrictions("prov")
        r.add_exact("foo", ["bar"])
        with self.assertRaisesRegex(
            ValueError,
            r"prov: exact match for tag foo specified multiple times",
        ):
            r.add_exact("foo", ["bar"])

    def test_add_prefix(self) -> None:
        r = ProvenanceRestrictions("foo")
        r.add_prefix("foo", ("bar",))
        r.add_prefix("wibble", ["wobble"])
        self.assertEqual(r.exact, {})
        self.assertEqual(
            r.prefixes,
            [
                ("foo", {"bar"}),
                ("wibble", {"wobble"}),
            ],
        )

    def test_filter_set(self) -> None:
        r = ProvenanceRestrictions("test")
        r.add_prefix("group", ["system"])
        r.add_exact("official:foo", ["system", "scope:foo"])
        r.add_exact("official:bar", ["system", "scope:bar"])
        r.add_prefix("official:bar", ["scope:bar"])
        for provenance, tags, expected in (
            ("foo", set(), True),
            ("foo", {"foo", "bar"}, True),
            ("system", {"group:foo", "group:bar", "baz"}, True),
            ("other", {"group:foo", "group:bar", "baz"}, {"baz"}),
            (
                "system",
                {"group:foo", "official:foo", "official:bar"},
                {"group:foo", "official:foo"},
            ),
            (
                "scope:foo",
                {"group:foo", "official:foo", "official:bar"},
                {"official:foo"},
            ),
            (
                "scope:bar",
                {"group:foo", "official:foo", "official:bar"},
                {"official:bar"},
            ),
        ):
            with self.subTest(provenance=provenance, tags=repr(tags)):
                if expected is True:
                    expected = tags
                self.assertEqual(r.filter_set(provenance, tags), expected)


class DerivationRuleParserTests(TestCase):
    """Tests for :py:class:`DerivationRuleParser`."""

    def test_token(self) -> None:
        parser = DerivationRuleParser("foo and bar")
        self.assertEqual(
            parser.token(0),
            DerivationRuleToken(DerivationRuleTokenType.TAG, "foo"),
        )
        self.assertEqual(
            parser.token(1),
            DerivationRuleToken(DerivationRuleTokenType.AND, None),
        )
        self.assertEqual(
            parser.token(2),
            DerivationRuleToken(DerivationRuleTokenType.TAG, "bar"),
        )
        self.assertEqual(
            parser.token(3),
            DerivationRuleToken(DerivationRuleTokenType.END, None),
        )
        self.assertEqual(
            parser.token(15),
            DerivationRuleToken(DerivationRuleTokenType.END, None),
        )

    def test_error(self) -> None:
        parser = DerivationRuleParser("foo and bar")
        with self.assertRaisesRegex(
            ValueError,
            re.escape("syntax error: found 'tag', expected 'eof'"),
        ):
            parser.error(0, DerivationRuleTokenType.END)
        with self.assertRaisesRegex(
            ValueError,
            re.escape("syntax error: found 'and', expected one of 'and', 'or'"),
        ):
            parser.error(
                1, DerivationRuleTokenType.AND, DerivationRuleTokenType.OR
            )

    def test_expect(self) -> None:
        parser = DerivationRuleParser("foo and bar")
        parser.expect(0, DerivationRuleTokenType.TAG)
        with self.assertRaisesRegex(
            ValueError,
            re.escape("syntax error: found 'tag', expected 'and'"),
        ):
            parser.expect(0, DerivationRuleTokenType.AND)

    def test_tokens(self) -> None:
        def toks(*args: str | tuple[str, str]) -> list[DerivationRuleToken]:
            res: list[DerivationRuleToken] = []
            for arg in args:
                if isinstance(arg, str):
                    res.append(
                        DerivationRuleToken(DerivationRuleTokenType(arg), None)
                    )
                else:
                    res.append(
                        DerivationRuleToken(
                            DerivationRuleTokenType(arg[0]), arg[1]
                        )
                    )
            return res

        for value, tokens in (
            ("", toks()),
            ("   ", toks()),
            ("and", toks("and")),
            ("or", toks("or")),
            ("foo", toks(("tag", "foo"))),
            (
                "_foo foo_ fo-o f_oo fo2 1f00",
                toks(
                    ("tag", "_foo"),
                    ("tag", "foo_"),
                    ("tag", "fo-o"),
                    ("tag", "f_oo"),
                    ("tag", "fo2"),
                    ("tag", "1f00"),
                ),
            ),
            (
                "()and tag)tag:foo   ",
                toks("(", ")", "and", ("tag", "tag"), ")", ("tag", "tag:foo")),
            ),
        ):
            with self.subTest(value=value):
                parser = DerivationRuleParser(value)
                self.assertEqual(parser.tokens, tokens)

    def test_tokens_invalid_string(self) -> None:
        for value, pos in (
            ("/", 1),
            (" /", 2),
            ("tag@tag", 4),
            ("[tag]", 1),
            ("tåg", 2),
        ):
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(
                    ValueError, f"Invalid character at position {pos}"
                ),
            ):
                DerivationRuleParser(value)

    def test_as_expr(self) -> None:
        for value, parsed in (
            ("tag", "'tag' in tags"),
            ("not tag", "not 'tag' in tags"),
            ("(tag)", "'tag' in tags"),
            ("   (  tag  )   ", "'tag' in tags"),
            ("tag1 and tag2", "'tag1' in tags and 'tag2' in tags"),
            (
                "tag1 and tag2 and tag3",
                "('tag1' in tags and 'tag2' in tags) and 'tag3' in tags",
            ),
            ("tag1 or tag2", "'tag1' in tags or 'tag2' in tags"),
            (
                "tag1 or tag2 or tag3",
                "'tag1' in tags or ('tag2' in tags or 'tag3' in tags)",
            ),
            (
                "tag1 and tag2 or tag3",
                "'tag1' in tags and 'tag2' in tags or 'tag3' in tags",
            ),
            (
                "tag and (tag1 or tag2)",
                "'tag' in tags and ('tag1' in tags or 'tag2' in tags)",
            ),
            (
                "(tag1 and not tag2) or tag3",
                "'tag1' in tags and (not 'tag2' in tags) or 'tag3' in tags",
            ),
            (
                "tag1 or tag2 and tag3",
                "'tag1' in tags or ('tag2' in tags and 'tag3' in tags)",
            ),
            ("not tag1 and tag2", "not 'tag1' in tags and 'tag2' in tags"),
            (
                "not not not (((tag1))) or tag3",
                "not not not 'tag1' in tags or 'tag3' in tags",
            ),
            (
                "tag1 and not tag2 and tag3",
                "('tag1' in tags and (not 'tag2' in tags)) and 'tag3' in tags",
            ),
            (
                "tag1 and (tag2 or tag3)",
                "'tag1' in tags and ('tag2' in tags or 'tag3' in tags)",
            ),
            ("fooandbar", "'fooandbar' in tags"),
            ("fooorbar", "'fooorbar' in tags"),
        ):
            with self.subTest(value=value):
                parser = DerivationRuleParser(value)
                expr = parser.as_expr()
                self.assertEqual(ast.unparse(expr), parsed)

    def test_as_expr_invalid_syntax(self) -> None:
        for expr, message in (
            (
                "foo(",
                "syntax error: found '(',"
                " expected one of 'and', 'or', ')', 'eof'",
            ),
            (
                "foo bar",
                "syntax error: found 'tag',"
                " expected one of 'and', 'or', ')', 'eof'",
            ),
            (
                "foo and",
                "syntax error: found 'eof', expected one of 'tag', 'not', '('",
            ),
            (
                "or bar",
                "syntax error: found 'or', expected one of 'tag', 'not', '('",
            ),
            (
                "()",
                "syntax error: found ')', expected one of 'tag', 'not', '('",
            ),
            (
                "(or)",
                "syntax error: found 'or', expected one of 'tag', 'not', '('",
            ),
            (
                "(and)",
                "syntax error: found 'and', expected one of 'tag', 'not', '('",
            ),
            (
                "foo.__globals__",
                "Invalid character at position 4",
            ),
            (
                "foo + bar",
                "Invalid character at position 5",
            ),
            ("' or \"", "Invalid character at position 1"),
        ):
            with (
                self.subTest(expr=expr),
                self.assertRaisesRegex(ValueError, re.escape(message)),
            ):
                parser = DerivationRuleParser(expr)
                parser.as_expr()

    def test_as_function(self) -> None:
        parser = DerivationRuleParser("foo")
        f = parser.as_function("test")
        self.assertTrue(f({"foo", "bar"}))
        self.assertFalse(f({"bar"}))


class DerivationRulesTests(TestCase):
    """Tests for :py:class:`DerivationRules`."""

    def test_provenance(self) -> None:
        r = DerivationRules(provenance="foo")
        self.assertEqual(r.provenance, "foo")

    def test_compute(self) -> None:
        r = DerivationRules(provenance="test")
        r.add_rule("dd or dm", {"debian"})
        r.add_rule("(dd or dm) and dsa", {"embargoed"})
        r.add_rule("debian", {"official"})
        for tags, expected in (
            (set(), set()),
            ({"foo"}, set()),
            ({"dd"}, {"debian"}),
            ({"dm"}, {"debian"}),
            ({"dd", "dsa"}, {"debian", "embargoed"}),
            ({"dm", "dsa"}, {"debian", "embargoed"}),
            ({"foo", "dsa"}, set()),
            ({"foo", "debian"}, {"official"}),
        ):
            with self.subTest(tags=repr(tags)):
                self.assertEqual(r.compute(tags), expected)
