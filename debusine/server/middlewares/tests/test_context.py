# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for the ContextMiddleware."""
from contextvars import ContextVar
from typing import Any, cast
from unittest import IsolatedAsyncioTestCase, TestCase

import django.http

from debusine.server.middlewares.context import (
    ContextMiddleware,
    ContextMiddlewareChannels,
)


class ContextMiddlewareTests(TestCase):
    """Test ContextMiddleware."""

    def test_preserve_context(self) -> None:
        """Make sure context works as intended on sync views."""
        test_context: ContextVar[int] = ContextVar("test_context", default=0)

        def view(request):  # noqa: U100
            self.assertEqual(test_context.get(), 0)
            test_context.set(1)
            self.assertEqual(test_context.get(), 1)

        wrapped_view = ContextMiddleware(view)
        wrapped_view(cast(django.http.HttpRequest, None))

        self.assertEqual(test_context.get(), 0)


class ContextMiddlewareChannelsTests(IsolatedAsyncioTestCase):
    """Test ContextMiddlewareChannels."""

    async def test_preserve_context(self) -> None:
        """Make sure context works as intended on ssync views."""
        test_context: ContextVar[int] = ContextVar("test_context", default=0)

        async def view(scope, receive, send):  # noqa: U100
            self.assertEqual(test_context.get(), 0)
            test_context.set(1)
            self.assertEqual(test_context.get(), 1)

        wrapped_view = ContextMiddlewareChannels(view)
        await wrapped_view(cast(dict[str, Any], None), None, None)

        self.assertEqual(test_context.get(), 0)
