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

from worker.config import ConfigHandler


class StringIOAutoRewind(io.StringIO):
    """Add functionality to io.StringIO to facilitate reading the output."""

    def read_all(self, *args, **kwargs):
        """Return all the contents."""
        old_position = self.tell()
        self.seek(0)
        contents = super().read(*args, **kwargs)
        self.seek(old_position)
        return contents


class TestConfigHandler(unittest.TestCase):
    """Test of ConfigHandler class."""

    def setUp(self):
        """Set up TestConfigHandler."""
        self._stderr = StringIOAutoRewind()

    def test_get_key_succeeds(self):
        """ConfigHandler.get_key returns the value of a key."""
        config_writer = ConfigParser()
        config_writer.add_section('General')

        debusine_url = 'http://localhost'
        config_writer['General']['debusine_url'] = debusine_url

        with TestConfigHandler._configuration_temp_directory(config_writer) \
                as config_dir:
            config_handler = ConfigHandler(directories=[config_dir],
                                           stderr=self._stderr)
            read_debusine_url = config_handler['General']['debusine_url']

            self.assertEqual(read_debusine_url, debusine_url)

            self.assertEqual(self._stderr.read_all(), '')

    def test_get_key_missing_section(self):
        """ConfigHandler.get_key with a non-existing section aborts.

        ConfigHandler writes a message to stderr and raises SystemExit.
        """
        config_writer = ConfigParser()

        with TestConfigHandler._configuration_temp_directory(config_writer) \
                as config_dir:
            config_handler = ConfigHandler(directories=[config_dir],
                                           stderr=self._stderr)

            with self.assertRaisesRegex(KeyError, 'A non existing section'):
                config_handler['A non existing section']

                self.assertEqual(self._stderr.read_all(), '')

    def test_get_key_missing_key(self):
        """ConfigHandler.get_key with a non-existing key aborts.

        ConfigHandler writes a message to stderr and raises SystemExit.
        """
        config_writer = ConfigParser()
        config_writer.add_section('General')

        with TestConfigHandler._configuration_temp_directory(config_writer) as \
                config_dir:
            config_handler = ConfigHandler(directories=[config_dir],
                                           stderr=self._stderr)

            with self.assertRaisesRegex(KeyError, 'debusine_url'):
                config_handler['General']['debusine_url']

                self.assertEqual(self._stderr.read_all(), '')

    def test_choose_from_force_directory_succeeds(self):
        """ConfigHandler._choose_directory returns the force directory.

        The force_directory exists.
        """
        with tempfile.TemporaryDirectory() as temp_directory:
            config = ConfigHandler(directories=[temp_directory],
                                   stderr=self._stderr)

            selected_directory = config._choose_directory(
                directories=[temp_directory])

            self.assertEqual(temp_directory, selected_directory)

            self.assertEqual(self._stderr.read_all(), '')

    def test_choose_from_force_directory_fails(self):
        """
        ConfigHandler._choose_directory aborts.

        The force_directory does not exist.
        """
        config = ConfigHandler(directories=['/'], stderr=self._stderr)
        directory = '/this/directory/does/not/exist/024024024'

        with self.assertRaisesRegex(SystemExit, '1'):
            config._choose_directory(directories=[directory])

        self.assertEqual(f"Configuration directory cannot "
                         f"be found in: ['{directory}']\n",
                         self._stderr.read_all())

    def test_choose_from_default_directories_fails(self):
        """
        ConfigHandler._choose_directory from the default directories aborts.

        Default directories do not exist.
        """
        directory = '/this/directory/no/exist'

        with self.assertRaisesRegex(SystemExit, '1'):
            ConfigHandler(stderr=self._stderr,
                          directories=[directory])

        self.assertEqual(f"Configuration directory cannot be found in: "
                         f"['{directory}']\n",
                         self._stderr.read_all())

    def test_choose_from_default_directories_succeeds(self):
        """
        ConfigHandler._choose_directory from the default directories works.

        Returns the directory that exist.
        """
        with tempfile.TemporaryDirectory() as temp_directory:
            TestConfigHandler._create_configuration(temp_directory)
            default_directories = ['/this/directory/does/not/exist/242',
                                   temp_directory]

            config = ConfigHandler(directories=default_directories)

            self.assertEqual(temp_directory, config._configuration_directory)

            self.assertEqual(self._stderr.read_all(), '')

    def test_read_token_succeeds(self):
        """ConfigHandler.read_token returns the token."""
        with tempfile.TemporaryDirectory() as temp_directory:
            token = 'a84b92e3c3379733bf0d2b25700c4c'
            with open(os.path.join(temp_directory, 'token'), 'w') as token_file:
                token_file.write(token)

                Path(token_file.name).chmod(0o600)

            config = ConfigHandler(directories=[temp_directory])
            read_token = config.read_token()

            self.assertEqual(token, read_token)

            self.assertEqual(self._stderr.read_all(), '')

    def test_read_token_file_does_not_exist(self):
        """ConfigHandler.read_token returns None for non-existing file."""
        with tempfile.TemporaryDirectory() as temp_directory:
            config = ConfigHandler(directories=temp_directory)
            token = config.read_token()
            self.assertIsNone(token)

            self.assertEqual(self._stderr.read_all(), '')

    def test_read_token_too_open_fails(self):
        """ConfigHandler.read_token aborts: too open permissions."""
        with tempfile.TemporaryDirectory() as temp_directory:
            token = 'a84b92e3c3379733bf0d2b25700c4c'
            with open(os.path.join(temp_directory, 'token'), 'w') as token_file:
                token_file.write(token)

                Path(token_file.name).chmod(0o640)

            config = ConfigHandler(directories=[temp_directory],
                                   stderr=self._stderr)

            with self.assertRaisesRegex(SystemExit, '2'):
                config.read_token()

            self.assertEqual(f'Permission too open for {token_file.name}. '
                             f'Make sure that the file is not accessible '
                             f'by group or others\n',
                             self._stderr.read_all())

    def test_write_token_succeeds(self):
        """ConfigHandler.write_token writes the token."""
        with tempfile.TemporaryDirectory() as temp_directory:
            token = 'a84b92e3c3379733bf0d2b25700c4c'
            config = ConfigHandler(directories=[temp_directory])
            config.write_token(token)

            token_file = os.path.join(temp_directory, 'token')

            with open(token_file) as file:
                self.assertEqual(file.read(), token)

            config._file_permissions_are_restricted_or_abort(token_file)

            self.assertEqual(self._stderr.read_all(), '')

    def test_write_token_failure(self):
        """ConfigHandler.write_token cannot write to the token file."""
        with tempfile.TemporaryDirectory() as temp_directory:
            config = ConfigHandler(directories=[temp_directory],
                                   stderr=self._stderr)

        with self.assertRaisesRegex(SystemExit, '1'):
            # it fails because temp_directory has already been deleted
            config.write_token('some-random-token')

        token_file = os.path.join(temp_directory, 'token')
        self.assertEqual(f"Cannot open token file: [Errno 2] "
                         f"No such file or directory: '{token_file}'\n",
                         self._stderr.read_all())

    @staticmethod
    def _create_configuration(directory, configuration_str=None):
        """
        Create a file named config.ini in @p directory

        If @p configuration is None writes an empty section,
        else @p configuration.
        """
        if configuration_str is None:
            configuration_str = '[General]\n'

        with open(os.path.join(directory, 'config.ini'), 'w') as config_file:
            config_file.write(configuration_str)

    @staticmethod
    @contextlib.contextmanager
    def _configuration_temp_directory(configuration):
        """
        Create a context to create a configuration file in a new directory.

        Writes @p configuration and returns the path of the temporary directory.
        """
        with tempfile.TemporaryDirectory() as temp_directory:
            config_file_name = os.path.join(temp_directory, 'config.ini')
            with open(config_file_name, 'w') as config_file:
                configuration.write(config_file)

            yield temp_directory
