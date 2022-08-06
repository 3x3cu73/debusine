# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Tests for generic signals."""
import asyncio
import inspect

from asgiref.sync import async_to_sync

from channels.layers import get_channel_layer

from django.test import TestCase

from debusine.db.models import Token, WorkRequest, Worker
from debusine.server.signals import (
    notify_work_request_changed,
    notify_worker_changed,
    notify_worker_token_disabled,
)


def _method_has_kwargs(method):
    """
    Assert method has kwargs: suitable for being a signal.

    This is enforced by Django when settings.DEBUG=True. Tests are
    executed with settings.DEBUG=False so the test re-implements Django
    validation to make sure that `**kwargs` is a parameter in the method
    (otherwise is detected only in production).
    """
    parameters = inspect.signature(method).parameters

    return any(  # pragma: no cover
        p for p in parameters.values() if p.kind == p.VAR_KEYWORD
    )


def _create_channel_and_group(group_name):
    """
    Create a channel and add a group with group_name.

    Return the (channel_layer, channel_name)
    """
    channel_layer = get_channel_layer()
    channel_name = async_to_sync(channel_layer.new_channel)()
    async_to_sync(channel_layer.group_add)(group_name, channel_name)

    return channel_layer, channel_name


class NotifyWorkRequestChangedTests(TestCase):
    """Tests for notify_work_request_changed."""

    def test_signal_receiver_has_kwargs(self):
        """Assert notify_work_request_changed has `**kwargs`."""
        self.assertTrue(_method_has_kwargs(notify_work_request_changed))

    def test_message_is_sent(self):
        """Message is sent to the token key group channel."""
        token = Token.objects.create()

        worker = Worker.objects.create_with_fqdn(fqdn="debusine", token=token)

        channel_layer, channel_name = _create_channel_and_group(token.key)

        # WorkRequest creation will trigger a "work_request.changed"
        # notification.
        work_request = WorkRequest.objects.create(worker=worker)

        self.assertEqual(
            async_to_sync(channel_layer.receive)(channel_name),
            {
                "type": "work_request.changed",
                "work_request_id": work_request.id,
            },
        )

    def test_message_is_not_sent(self):
        """Message is sent to the token key group channel."""
        work_request = WorkRequest.objects.create()

        # notify_work_request_changed is a no-operation
        # In this test we check that is not raising any exception
        # (for example, is not trying to access work_request.worker.token.key
        # which would fail)
        # The test cannot listen+timeout a channel because WorkRequest
        # does not have an associated Worker (this is the test). Because
        # it does not have a Worker with an associated token.key there isn't
        # a sensible channel to listen to
        notify_work_request_changed(None, work_request)


class NotifyWorkerChangedTests(TestCase):
    """Tests for notify_worker_changed."""

    def test_signal_receiver_has_kwargs(self):
        """Assert notify_worker_changed `**kwargs`."""
        self.assertTrue(_method_has_kwargs(notify_worker_changed))

    def test_message_is_sent(self):
        """Message is sent to the token key group channel."""
        token = Token.objects.create()

        channel_layer, channel_name = _create_channel_and_group(token.key)

        # Worker creation will trigger a "worker.changed" notification
        Worker.objects.create_with_fqdn(fqdn="debusine", token=token)

        self.assertEqual(
            async_to_sync(channel_layer.receive)(channel_name),
            {"type": "worker.changed"},
        )


class NotifyWorkerTokenDisabledTests(TestCase):
    """Tests for notify_worker_token_disabled."""

    def test_signal_receiver_has_kwargs(self):
        """Assert notify_worker_token_disabled has `**kwargs`."""
        self.assertTrue(_method_has_kwargs(notify_worker_token_disabled))

    def test_message_is_not_sent(self):
        """Test Token with an associated worker: message is sent."""
        token = Token.objects.create()

        channel_layer, channel_name = _create_channel_and_group(token.key)

        token.disable()

        with self.assertRaises(asyncio.exceptions.TimeoutError):
            async_to_sync(asyncio.wait_for)(
                channel_layer.receive(channel_name), timeout=0.1
            )

    def test_message_is_sent(self):
        """Test Token with an associated worker: message is sent."""
        token = Token.objects.create()
        Worker.objects.create_with_fqdn(fqdn="debusine", token=token)

        channel_layer, channel_name = _create_channel_and_group(token.key)

        token.disable()

        self.assertEqual(
            async_to_sync(channel_layer.receive)(channel_name),
            {"type": "worker.disabled"},
        )
