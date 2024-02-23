# Copyright 2024 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine celery configuration."""

import os
from typing import Any

from celery import Celery
from celery.signals import worker_init, worker_shutdown
from celery.worker import WorkController

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "debusine.project.settings")

app = Celery("debusine")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


@worker_init.connect
def connect_worker(*, sender: WorkController, **kwargs: Any) -> None:
    """Set up and connect an appropriate :class:`Worker` when Celery starts."""
    from debusine.db.models import Worker
    from debusine.tasks import BaseTask
    from debusine.tasks.executors import analyze_worker_all_executors
    from debusine.worker.system_information import WorkerType, system_metadata

    worker = Worker.objects.get_or_create_celery()
    worker.concurrency = sender.concurrency
    worker.save()

    metadata = {}
    metadata.update(system_metadata(WorkerType.CELERY))
    metadata.update(analyze_worker_all_executors())
    metadata.update(BaseTask.analyze_worker_all_tasks())

    worker.set_dynamic_metadata(metadata)
    worker.mark_connected()


@worker_shutdown.connect
def disconnect_worker(**kwargs: Any) -> None:
    """Disconnect the appropriate :class:`Worker` when Celery exits."""
    from debusine.db.models import Worker

    Worker.objects.get_or_create_celery().mark_disconnected()
