# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Table ordering definitions."""

from collections.abc import Sequence
from typing import Any, TypeAlias, assert_never, cast

from django.db.models import F
from django.db.models.expressions import OrderBy

OrderBys: TypeAlias = str | F | OrderBy | Sequence[str | F | OrderBy]


def to_order_by(val: str | F | OrderBy) -> OrderBy:
    """Convert the argument to an F-expression if needed."""
    match val:
        case str():
            if val.startswith("-"):
                return F(val[1:]).desc()
            else:
                return F(val).asc()
        case F():
            return val.asc()
        case OrderBy():
            return val
        case _ as unreachable:
            assert_never(unreachable)


def order_by_tuple(arg: OrderBys) -> tuple[OrderBy, ...]:
    """Normalize an argument to a tuple of OrderBy expressions."""
    match arg:
        case str() | F() | OrderBy():
            return (to_order_by(arg),)
        case _:
            return tuple(to_order_by(x) for x in arg)


class Ordering:
    """OrderBy expression for ascending and descending ordering."""

    #: QuerySet.order_by arguments for ascending sort
    asc: tuple[OrderBy, ...]
    #: QuerySet.order_by arguments for descending sort
    desc: tuple[OrderBy, ...]

    def __init__(
        self,
        asc: OrderBys,
        desc: OrderBys | None = None,
    ) -> None:
        """Convert arguments to OrderBy expressions."""
        self.asc = order_by_tuple(asc)
        if desc is None:
            self.desc = tuple(
                cast(OrderBy, x.copy().reverse_ordering()) for x in self.asc
            )
        else:
            self.desc = order_by_tuple(desc)

    def __repr__(self) -> str:
        """Generate a string representation useful for tests."""
        return f"Ordering(asc={self.asc!r}, desc={self.desc!r})"

    def __eq__(self, other: Any) -> bool:
        """Two Orderings are equal if their asc/desc fields match."""
        if not isinstance(other, self.__class__):
            return False
        return (
            [repr(x) for x in self.asc],
            [repr(x) for x in self.desc],
        ) == (
            [repr(x) for x in other.asc],
            [repr(x) for x in other.desc],
        )
