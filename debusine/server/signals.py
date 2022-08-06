# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Signals used in the application."""

from asgiref.sync import async_to_sync

from channels.layers import get_channel_layer

from django.db.models.signals import post_save
from django.dispatch import Signal, receiver

from debusine.db.models import Token, WorkRequest, Worker


@receiver(
    post_save, sender=WorkRequest, dispatch_uid="NotifyWorkRequestChanged"
)
def notify_work_request_changed(
    sender, instance: WorkRequest, **kwargs  # noqa: U100
):
    """Send a message to the Worker's token's group to notify a change."""
    # This method cannot be "async" because the calls from Django to this
    # method does not wait for it.
    if instance.worker:
        async_to_sync(get_channel_layer().group_send)(
            instance.worker.token.key,
            {"type": "work_request.changed", "work_request_id": instance.id},
        )


@receiver(post_save, sender=Worker, dispatch_uid="NotifyWorkerChanged")
def notify_worker_changed(sender, instance: Worker, **kwargs):  # noqa: U100
    """Send a message to the Worker's token's group to notify a change."""
    # This method cannot be "async" because the calls from Django to this
    # method does not wait for it.
    async_to_sync(get_channel_layer().group_send)(
        instance.token.key, {"type": "worker.changed"}
    )


token_disabled = Signal()


@receiver(token_disabled)
def notify_worker_token_disabled(sender, token_id, **kwargs):  # noqa: U100
    """Notify to the WorkerConsumer that a worker has been disabled."""
    try:
        # If token is not assigned to a worker it does nothing.
        token = Token.objects.get(id=token_id)
        Worker.objects.get(token=token)
    except Worker.DoesNotExist:
        return

    async_to_sync(get_channel_layer().group_send)(
        token.key, {"type": "worker.disabled"}
    )
