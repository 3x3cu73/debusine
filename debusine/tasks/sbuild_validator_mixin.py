# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Mixin to validate a sbuild build."""

from pathlib import Path

from debusine.client import utils
from debusine.tasks import sbuild_utils
from debusine.utils import calculate_hash


class SbuildValidatorMixin:
    """Class to implement check_build_consistency for a Sbuild build."""

    @classmethod
    def check_build_consistency(cls, build_directory: Path) -> bool:
        """
        Validate build_directory.

        Verify that no unexpected files in the directory, all the files
        in .changes exist in the directory and have the correct hash, etc.

        If there are any error: write it to the file
        build_directory / self._VALIDATION_ERRORS_LOG_NAME

        :return: True if checks passed, False otherwise

        """
        errors = set()

        files_in_directory: set[Path] = set(build_directory.glob("*"))

        # The file cls._CONFIG_FOR_BUILD_LOG_NAME might exist but is not
        # expected in the .changes file: remove it from
        # files_in_directory
        try:
            files_in_directory.remove(
                build_directory / cls._CONFIG_FOR_BUILD_LOG_NAME
            )
        except KeyError:
            pass

        # Files ending in .changes or .build: exist in the directory
        # but are not taken in account for the checks: remove them from
        # files_in_directory
        for file in utils.find_files_suffixes(
            build_directory,
            [".dsc", ".changes", ".build"],
            include_symlinks=True,
        ):
            files_in_directory.remove(file)

        cls._validate_changes_file_contents(
            build_directory, errors, files_in_directory
        )

        cls._validate_dsc_file_contents(
            build_directory, errors, files_in_directory
        )

        # Check that no unexpected files exist in the directory
        # but not listed in the .changes or .dsc files
        if len(files_in_directory) > 0:
            files_in_directory_str = map(str, sorted(files_in_directory))
            files_in_directory_str = list(files_in_directory_str)

            errors.add(
                f"Files in directory not referenced "
                f"in .changes or .dsc: {files_in_directory_str}"
            )

        if len(errors) > 0:
            errors = "\n".join(sorted(errors))
            (build_directory / cls._VALIDATION_ERRORS_LOG_NAME).write_text(
                errors
            )

        return len(errors) == 0

    @classmethod
    def _validate_dsc_file_contents(
        cls,
        build_directory: Path,
        errors: set[str],
        files_in_directory: set[Path],
    ):
        dsc_file = sbuild_utils.find_dsc(None, build_directory)

        dsc = sbuild_utils.read_dsc(dsc_file)

        if dsc is None:
            return

        cls._validate_deb822_file(
            dsc, build_directory, errors, files_in_directory
        )

    @classmethod
    def _validate_changes_file_contents(
        cls,
        build_directory: Path,
        errors: set[str],
        files_in_directory: set[Path],
    ):
        changes = sbuild_utils.read_changes(build_directory)
        cls._validate_deb822_file(
            changes, build_directory, errors, files_in_directory
        )

    @staticmethod
    def _validate_deb822_file(
        contents,
        build_directory: Path,
        errors: set[str],
        files_in_directory: set[Path],
    ):
        # hash algorithm to section
        hash_algorithm_to_section = {
            "sha1": "Checksums-Sha1",
            "sha256": "Checksums-Sha256",
            "md5": "Files",
        }
        # Each algorithm has a different field name when reading from
        # the deb822 file
        hash_algorithm_to_field = {
            "sha1": "sha1",
            "sha256": "sha256",
            "md5": "md5sum",
        }

        # It checks the file hashes for the given algorithms
        for hash_algorithm in ["sha1", "sha256", "md5"]:
            section_name = hash_algorithm_to_section[hash_algorithm]

            for file_in_changes in contents[section_name]:
                file = build_directory / file_in_changes["name"]

                if not file.is_file():
                    errors.add(
                        f'File in .changes does not exist: "{file.name}"'
                    )
                    continue

                field_name = hash_algorithm_to_field[hash_algorithm]
                expected_hash = file_in_changes[field_name]
                actual_hash = calculate_hash(file, hash_algorithm).hex()

                if expected_hash != actual_hash:
                    expected_size = file_in_changes["size"]
                    actual_size = file.stat().st_size
                    errors.add(
                        f"{hash_algorithm} "
                        f"for file {file.name} does not match: "
                        f"expected: {expected_hash} actual: {actual_hash}. "
                        f"Size expected: {expected_size} actual: {actual_size}"
                    )

                if file in files_in_directory:
                    files_in_directory.remove(file)
