# Copyright 2024 The Debusine developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the GenerateKey task."""

import base64
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from cryptography.x509 import load_pem_x509_certificate

from django.test import TransactionTestCase, override_settings

from nacl.public import PrivateKey, SealedBox

from debusine.artifacts import SigningKeyArtifact, WorkRequestDebugLogs
from debusine.artifacts.models import EmptyArtifactData
from debusine.signing.models import Key
from debusine.signing.tasks.generate_key import GenerateKey
from debusine.tasks.tests.helper_mixin import ExternalTaskHelperMixin
from debusine.test import TestHelpersMixin


class GenerateKeyTests(
    TestHelpersMixin, ExternalTaskHelperMixin[GenerateKey], TransactionTestCase
):
    """Test the :py:class:`GenerateKey` task."""

    databases = {"default", "signing_db"}

    def test_uefi(self):
        """Integration test: generate and store a real UEFI key."""
        signing_private_key = PrivateKey.generate()
        self.task = GenerateKey(
            task_data={"purpose": "uefi", "description": "A UEFI key"},
            dynamic_task_data={},
        )
        debusine_mock = self.mock_debusine()
        self.task.work_request_id = 1
        self.task.workspace_name = "System"
        debug_log_files_directory = TemporaryDirectory(prefix="debusine-tests-")
        self.addCleanup(debug_log_files_directory.cleanup)
        self.task._debug_log_files_directory = debug_log_files_directory

        with override_settings(
            DEBUSINE_SIGNING_PRIVATE_KEYS=[signing_private_key]
        ):
            self.assertTrue(self.task.execute())

        # The private key was encrypted using the configured service-wide
        # private key, and the public key has the correct subject.
        key = Key.objects.get(purpose=Key.Purpose.UEFI)
        self.assertEqual(
            load_pem_x509_certificate(
                bytes(key.public_key)
            ).subject.rfc4514_string(),
            "CN=A UEFI key",
        )
        self.assertEqual(key.private_key["storage"], "nacl")
        self.assertEqual(
            base64.b64decode(key.private_key["data"]["public_key"].encode()),
            bytes(signing_private_key.public_key),
        )
        SealedBox(signing_private_key).decrypt(
            base64.b64decode(key.private_key["data"]["encrypted"].encode())
        )

        # The task uploaded an artifact with the expected properties.
        debusine_mock.upload_artifact.assert_has_calls(
            [
                mock.call(
                    SigningKeyArtifact.create(
                        "uefi", key.fingerprint, key.public_key
                    ),
                    workspace="System",
                    work_request=1,
                ),
                mock.call(
                    WorkRequestDebugLogs(
                        category=WorkRequestDebugLogs._category,
                        data=EmptyArtifactData(),
                        files={
                            "cmd-output.log": (
                                Path(debug_log_files_directory.name)
                                / "cmd-output.log"
                            )
                        },
                    ),
                    workspace="System",
                    work_request=1,
                ),
            ]
        )
