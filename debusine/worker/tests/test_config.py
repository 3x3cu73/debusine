# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Test for the Config class."""
import contextlib
import io
import os
import tempfile
import unittest
from configparser import ConfigParser
from pathlib import Path
from unittest import mock
from unittest.mock import PropertyMock

from debusine.test import TestHelpersMixin
from debusine.worker.config import ConfigHandler


class ConfigHandlerTests(TestHelpersMixin, unittest.TestCase):
    """Tests for ConfigHandler class."""

    def setUp(self):
        """Set up ConfigHandlerTests."""
        self.stderr = io.StringIO()

    @staticmethod
    @contextlib.contextmanager
    def _temporary_directory():
        with tempfile.TemporaryDirectory(
            prefix='debusine-Worker-ConfigHandlerTests-'
        ) as temp_directory:
            yield temp_directory

    def test_get_key_missing_section(self):
        """ConfigHandler.get_key with a non-existing section aborts.

        ConfigHandler writes a message to stderr and raises SystemExit.
        """
        with self.configuration_temp_directory({}) as config_dir:
            config_handler = self.build_config_handler(directories=[config_dir])

            with self.assertRaisesRegex(KeyError, 'A non existing section'):
                config_handler['A non existing section']

            self.assertEqual(self.stderr.getvalue(), '')

    def test_get_key_missing_key(self):
        """
        ConfigHandler.get_key with a non-existing key aborts.

        ConfigHandler writes a message to stderr and raises SystemExit.
        """
        with self.configuration_temp_directory({}) as config_dir:
            config_handler = self.build_config_handler(directories=[config_dir])

            with self.assertRaisesRegex(KeyError, 'debusine-url'):
                config_handler['General']['debusine-url']

            self.assertEqual(self.stderr.getvalue(), '')

    def test_choose_from_force_directory_succeeds(self):
        """ConfigHandler._choose_directory returns the force directory.

        The force_directory exists.
        """
        with self._temporary_directory() as temp_directory:
            config = self.build_config_handler(directories=[temp_directory])

            selected_directory = config._choose_directory(
                directories=[temp_directory]
            )

            self.assertEqual(temp_directory, selected_directory)

            self.assertEqual(self.stderr.getvalue(), '')

    def test_choose_from_force_directory_fails(self):
        """
        ConfigHandler._choose_directory aborts.

        The force_directory does not exist.
        """
        config = self.build_config_handler(directories=['/'])
        directory = '/this/directory/does/not/exist/024024024'

        with self.assertRaisesSystemExit(3):
            config._choose_directory(directories=[directory])

        self.assertEqual(
            f"Configuration directory cannot "
            f"be found in: ['{directory}']\n",
            self.stderr.getvalue(),
        )

    def test_choose_from_default_directories_fails(self):
        """
        ConfigHandler._choose_directory from the default directories aborts.

        Default directories do not exist.
        """
        directory = '/this/directory/no/exist'

        with mock.patch.object(
            ConfigHandler, 'default_directories', new=[directory]
        ):
            with self.assertRaisesSystemExit(3):
                self.build_config_handler()

        self.assertEqual(
            f"Configuration directory cannot be found in: "
            f"['{directory}']\n",
            self.stderr.getvalue(),
        )

    def test_choose_from_default_directories_succeeds(self):
        """
        ConfigHandler._choose_directory from the default directories works.

        Returns the directory that exist.
        """
        with self._temporary_directory() as temp_directory:
            self.create_configuration(temp_directory)
            default_directories = [
                '/this/directory/does/not/exist/242',
                temp_directory,
            ]
            with mock.patch.object(
                ConfigHandler, 'default_directories', new=default_directories
            ):
                config = self.build_config_handler()

            self.assertEqual(temp_directory, config._configuration_directory)

            self.assertEqual(self.stderr.getvalue(), '')

    @classmethod
    @contextlib.contextmanager
    def _temporary_directory_with_token_file(cls, token):
        with cls._temporary_directory() as temp_directory:
            token_path = os.path.join(temp_directory, 'token')
            fd = os.open(token_path, os.O_WRONLY | os.O_CREAT, mode=0o600)
            os.write(fd, token.encode('utf-8'))
            os.close(fd)

            yield temp_directory

    def test_token_succeeds(self):
        """ConfigHandler.token returns the token."""
        token = 'a84b92e3c3379733bf0d2b25700c4c'

        with self._temporary_directory_with_token_file(token) as temp_directory:
            config = self.build_config_handler(directories=[temp_directory])

            self.assertEqual(config.token, token)

    def test_token_strip_new_line(self):
        """
        ConfigHandler.token returns the token without a new line

        If the token file had a newline after the token: it's stripped.
        """
        with self._temporary_directory() as temp_directory:
            token = 'a84b92e3c3379733bf0d2b25700c4c'
            with open(os.path.join(temp_directory, 'token'), 'w') as token_file:
                token_file.write(token + '\n')

                Path(token_file.name).chmod(0o600)

                config = self.build_config_handler(directories=[temp_directory])

            self.assertEqual(config.token, token)
            self.assertEqual(self.stderr.getvalue(), '')

    def test_token_file_does_not_exist(self):
        """ConfigHandler.token returns None for non-existing file."""
        with self._temporary_directory() as temp_directory:
            config = self.build_config_handler(directories=temp_directory)
            # config.token access the token file
            self.assertIsNone(config.token)

            self.assertEqual(self.stderr.getvalue(), '')

    def test_token_too_open_fails(self):
        """ConfigHandler.token aborts: too open permissions."""
        with self._temporary_directory() as temp_directory:
            token = 'a84b92e3c3379733bf0d2b25700c4c'
            with open(os.path.join(temp_directory, 'token'), 'w') as token_file:
                token_file.write(token)

                Path(token_file.name).chmod(0o640)

            config = self.build_config_handler(directories=[temp_directory])

            with self.assertRaisesSystemExit(3):
                config.token

            self.assertEqual(
                f'Permission too open for {token_file.name}. '
                f'Make sure that the file is not accessible '
                f'by group or others\n',
                self.stderr.getvalue(),
            )

    def test_token_is_cached(self):
        """ConfigHandler.token caches the result"""
        token = 'a84b92e3c3379733bf0d2b25700c4c'

        with self._temporary_directory_with_token_file(token) as temp_directory:
            config = self.build_config_handler(directories=[temp_directory])
            self.assertEqual(config.token, token)

            with open(os.path.join(temp_directory, 'token'), 'w') as token_file:
                token_file.write('new-token\n')
                Path(token_file.name).chmod(0o600)

            # config.token return the first token because it is cached
            # (and it was not written via ConfigHandler.write_token which
            # clears the cache)
            self.assertEqual(config.token, token)

    def test_write_token_clean_cache(self):
        """ConfigHandler.write_token clears ConfigHandler.token cache"""
        token = 'a84b92e3c3379733bf0d2b25700c4c'

        with self._temporary_directory_with_token_file(token) as temp_directory:
            config = self.build_config_handler(directories=[temp_directory])
            self.assertEqual(config.token, token)

            config.write_token('new-token')
            # New token is returned
            self.assertEqual(config.token, 'new-token')

    def test_write_token_succeeds(self):
        """
        ConfigHandler.write_token writes the token.

        Asserts that it overwrites the existing token.
        """
        old_token = 'a84b92e3c3379733bf0d2b25700c4c'

        with self._temporary_directory_with_token_file(
            old_token
        ) as temp_directory:
            config = self.build_config_handler(directories=[temp_directory])

            new_token = 'new-token'

            # In order to assert that Config.write_token truncates the file
            # the new_token needs to be shorter than the old_token
            self.assertLess(len(new_token), len(old_token))

            # write_token must overwrite the existing token
            config.write_token(new_token)

            token_file = os.path.join(temp_directory, 'token')

            with open(token_file) as file:
                # Token has been written
                self.assertEqual(file.read(), new_token)

            self.assertEqual(config.token, new_token)

            config._file_permissions_are_restricted_or_fail(token_file)

            self.assertEqual(self.stderr.getvalue(), '')

    def test_write_token_failure(self):
        """ConfigHandler.write_token cannot write to the token file."""
        with self._temporary_directory() as temp_directory:
            config = self.build_config_handler(directories=[temp_directory])

        with self.assertRaisesSystemExit(3):
            # it fails because temp_directory has already been deleted
            config.write_token('some-random-token')

        token_file = os.path.join(temp_directory, 'token')
        self.assertEqual(
            f"Cannot open token file: [Errno 2] "
            f"No such file or directory: '{token_file}'\n",
            self.stderr.getvalue(),
        )

    def _mock_config_handle_property(self, property_to_mock):
        """Return a PropertyMock attached to ConfigHandler class"""
        # Attach mock to the property as described in https://docs.python.org/3/library/unittest.mock.html#unittest.mock.PropertyMock  # noqa: E501
        old_property = getattr(ConfigHandler, property_to_mock)
        mocked_property = PropertyMock()
        setattr(ConfigHandler, property_to_mock, mocked_property)
        self.addCleanup(setattr, ConfigHandler, property_to_mock, old_property)

        return mocked_property

    def test_validate_config_or_fail(self):
        """
        validate_config_or_fail() access Config.debusine_url and .token

        There are separate tests for the behaviour accessing the properties
         (to call Config._fail). Not re-implemented in this test to avoid
         repetition
        """
        with self._temporary_directory() as temp_directory:
            config = self.build_config_handler(directories=[temp_directory])

            mocked_token = self._mock_config_handle_property('token')
            debusine_url = self._mock_config_handle_property('debusine_url')

            config.validate_config_or_fail()

            mocked_token.assert_called_once_with()
            debusine_url.assert_called_once_with()

    def test_etc_config_lower_priority(self):
        """/etc/debusine/worker is the last directory to use for config"""
        self.assertEqual(
            ConfigHandler.default_directories[-1], '/etc/debusine/worker'
        )

    def build_config_handler(self, **kwargs):
        """Return a new ConfigHandler with kwargs and stderr=self.stderr"""
        return ConfigHandler(**kwargs, stderr=self.stderr)

    @staticmethod
    def create_configuration(directory, configuration_str='[General]\n'):
        """
        Create a file named config.ini in @p directory

        If @p configuration is None writes an empty section,
        else @p configuration.
        """
        with open(os.path.join(directory, 'config.ini'), 'w') as config_file:
            config_file.write(configuration_str)

    @classmethod
    @contextlib.contextmanager
    def configuration_temp_directory(cls, configuration):
        """
        Create a context to create a configuration file in a new directory.

        Creates a section named 'General' and writes @p configuration
        (expects a dictionary) in 'General'. Yields the name of the
        temporary directory.
        """
        with cls._temporary_directory() as temp_directory:
            config_file_name = os.path.join(temp_directory, 'config.ini')
            with open(config_file_name, 'w') as config_file:
                config_writer = ConfigParser()
                config_writer['General'] = configuration

                config_writer.write(config_file)

            yield temp_directory
