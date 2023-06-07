# Copyright 2021-2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the SbuildValidatorMixin class."""


from unittest import TestCase

from debusine.tasks.sbuild_validator_mixin import SbuildValidatorMixin
from debusine.test import TestHelpersMixin
from debusine.utils import calculate_hash


class TaskWithSbuildValidatorMixin(SbuildValidatorMixin):
    """Minimum class to test SbuildValidatorMixin."""

    _CONFIG_FOR_BUILD_LOG_NAME = "config_for_build.log"
    _VALIDATION_ERRORS_LOG_NAME = "validation_errors.log"


class SbuildValidatorMixinTests(TestHelpersMixin, TestCase):
    """Tests for SbuildValidatorMixin class."""

    def test_check_build_consistency_no_errors(self):
        """check_build_consistency() return an empty list: no errors."""
        sbuild_directory = self.create_temporary_directory()

        (file1 := sbuild_directory / "file1.deb").write_text("First file")
        (file2 := sbuild_directory / "file2.deb").write_text("Second file")

        # build_file does not cause any error
        (
            build_file := sbuild_directory
            / "hello_2.10-2_amd64-2023-05-08T10:04:40Z.build"
        ).write_text("the build file")

        # build_directory does not cause any error
        (sbuild_directory / "hello_2.10-2_amd64.build").symlink_to(build_file)

        changes_file = sbuild_directory / "hello.changes"

        (sbuild_directory / "hello.dsc").write_text("")

        # File named TaskWithSbuildValidatorMixin._CONFIG_FOR_BUILD_LOG_NAME
        # is ignored by SbuildValidatorMixin.check_build_consistency
        # (the file can exist and is not expected to be in the
        # hello.changes file)
        (
            sbuild_directory
            / TaskWithSbuildValidatorMixin._CONFIG_FOR_BUILD_LOG_NAME
        ).write_text("t")

        self.write_changes_file(changes_file, [file1, file2])

        self.assertTrue(
            TaskWithSbuildValidatorMixin.check_build_consistency(
                sbuild_directory
            )
        )

        self.assertFalse(
            (
                sbuild_directory
                / TaskWithSbuildValidatorMixin._VALIDATION_ERRORS_LOG_NAME
            ).exists()
        )

    def test_check_build_consistency_missing_file(self):
        """check_build_consistency() return an error: one file is missing."""
        sbuild_directory = self.create_temporary_directory()

        (file1 := sbuild_directory / "file1.deb").write_text("First file")
        (file2 := sbuild_directory / "file2.deb").write_text("Second file")

        changes_file = sbuild_directory / "hello.changes"

        self.write_changes_file(changes_file, [file1, file2])

        file2.unlink()

        self.assertFalse(
            TaskWithSbuildValidatorMixin.check_build_consistency(
                sbuild_directory
            )
        )

        self.assertEqual(
            (
                sbuild_directory
                / TaskWithSbuildValidatorMixin._VALIDATION_ERRORS_LOG_NAME
            ).read_text(),
            f'File in .changes does not exist: "{file2.name}"',
        )

    def test_check_consistency_files_in_dsc(self):
        """File in .dsc and in dir: check_build_consistency() return True."""
        sbuild_directory = self.create_temporary_directory()

        (file_in_dsc := sbuild_directory / "a_file.txt").write_text("Some file")
        dsc_file = sbuild_directory / "hello.dsc"
        self.write_dsc_file(dsc_file, [file_in_dsc])

        changes_file = sbuild_directory / "hello.changes"
        self.write_changes_file(changes_file, [dsc_file])

        self.assertTrue(
            TaskWithSbuildValidatorMixin.check_build_consistency(
                sbuild_directory
            )
        )

    def test_check_build_consistency_invalid_hash(self):
        """check_build_consistency() return an error: invalid hash."""
        sbuild_directory = self.create_temporary_directory()

        (file := sbuild_directory / "file1.deb").write_text("First file")
        expected_size = file.stat().st_size
        expected_sha256 = calculate_hash(file, "sha256").hex()
        expected_sha1 = calculate_hash(file, "sha1").hex()
        expected_md5 = calculate_hash(file, "md5").hex()

        changes_file = sbuild_directory / "hello.changes"

        self.write_changes_file(changes_file, [file])

        file.write_text("Something else")

        actual_size = file.stat().st_size
        actual_sha256 = calculate_hash(file, "sha256").hex()
        actual_sha1 = calculate_hash(file, "sha1").hex()
        actual_md5 = calculate_hash(file, "md5").hex()

        def format_error(
            hash_algo: str,
            filename: str,
            expected_hash: str,
            actual_hash: str,
            expected_size: int,
            actual_size: int,
        ):
            return (
                f'{hash_algo} for file {filename} does not match: '
                f'expected: {expected_hash} actual: {actual_hash}. '
                f'Size expected: {expected_size} actual: {actual_size}'
            )

        self.assertFalse(
            TaskWithSbuildValidatorMixin.check_build_consistency(
                sbuild_directory
            )
        )

        expected_errors = "\n".join(
            sorted(
                [
                    format_error(
                        "sha256",
                        file.name,
                        expected_sha256,
                        actual_sha256,
                        expected_size,
                        actual_size,
                    ),
                    format_error(
                        "sha1",
                        file.name,
                        expected_sha1,
                        actual_sha1,
                        expected_size,
                        actual_size,
                    ),
                    format_error(
                        "md5",
                        file.name,
                        expected_md5,
                        actual_md5,
                        expected_size,
                        actual_size,
                    ),
                ]
            )
        )

        self.assertEqual(
            (
                sbuild_directory
                / TaskWithSbuildValidatorMixin._VALIDATION_ERRORS_LOG_NAME
            ).read_text(),
            expected_errors,
        )

    def test_check_build_consistency_extra_file(self):
        """check_build_consistency() return an error: extra file."""
        build_directory = self.create_temporary_directory()
        changes_file = build_directory / "file.changes"

        (file1 := build_directory / "file1.deb").write_text("First file")

        self.write_changes_file(changes_file, [file1])

        (file2 := build_directory / "file2.deb").write_text("Second file")

        self.assertFalse(
            TaskWithSbuildValidatorMixin.check_build_consistency(
                build_directory
            )
        )

        self.assertEqual(
            (
                build_directory
                / TaskWithSbuildValidatorMixin._VALIDATION_ERRORS_LOG_NAME
            ).read_text(),
            f"Files in directory not referenced "
            f"in .changes or .dsc: [\'{str(file2)}\']",
        )
