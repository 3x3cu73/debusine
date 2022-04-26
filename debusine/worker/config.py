# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Config reader for the debusine workers."""
import os
import sys
from configparser import ConfigParser, NoOptionError, NoSectionError
from pathlib import Path


class ConfigHandler(ConfigParser):
    """Handle debusine worker configuration file (.ini format) and token."""

    default_directories = [
        '/etc/debusine/worker',
        str(Path.home() / '.config/debusine/worker'),
    ]

    def __init__(
        self, *, directories=None, stdout=sys.stdout, stderr=sys.stderr
    ):
        """Initialize variables and reads the configuration file."""
        super().__init__()

        self._stdout = stdout
        self._stderr = stderr

        self._token = None
        self._debusine_url = None

        if directories is None:
            directories = self.default_directories

        self._configuration_directory = self._choose_directory(directories)

        self.active_configuration_file = os.path.join(
            self._configuration_directory, 'config.ini'
        )

        self.read(self.active_configuration_file)

        self._token_file = os.path.join(self._configuration_directory, 'token')

    def _fail(self, message, *, exit_code):
        self._stderr.write(message + '\n')
        raise SystemExit(exit_code)

    def _choose_directory(self, directories):
        for possible_directory in directories:
            if os.path.isdir(possible_directory):
                return possible_directory

        self._fail(
            f'Configuration directory cannot be found in: {directories}',
            exit_code=3,
        )

    @property
    def token(self):
        """
        Return cached token or read it from the file

        When accessing the file checks that the permissions are correct. Raise
        SystemExit if the permissions are too open.
        """
        if self._token is not None:
            return self._token

        self._file_permissions_are_restricted_or_fail(self._token_file)

        try:
            with open(self._token_file) as f:
                self._token = f.read().rstrip('\n')
        except FileNotFoundError:
            pass

        return self._token

    @property
    def debusine_url(self):
        """Return the value of debusine-url key in [General]. Caches it."""
        if self._debusine_url is not None:
            return self._debusine_url

        self._debusine_url = self.get_section_key('General', 'debusine-url')

        return self._debusine_url

    def get_section_key(self, section, key):
        """
        Return value for the key in section

        :param section: name of the section
        :param key: key
        """
        try:
            value = self.get(section, key)
        except NoSectionError:
            self._fail(
                f'Missing required section "{section}" in the configuration '
                f'file ({self.active_configuration_file})',
                exit_code=2,
            )
        except NoOptionError:
            self._fail(
                f'Missing required key "debusine-url" in General section '
                f'in the configuration file '
                f'({self.active_configuration_file})',
                exit_code=2,
            )

        return value

    def _file_permissions_are_restricted_or_fail(self, file_path):
        try:
            valid = not bool(os.stat(file_path).st_mode & 0o077)
        except FileNotFoundError:
            # File is not found: the file permissions are not too open
            return

        if not valid:
            self._fail(
                f'Permission too open for {file_path}. '
                f'Make sure that the file is not accessible by '
                f'group or others',
                exit_code=3,
            )

    def write_token(self, token):
        """Write token into the token file."""
        try:
            fd = os.open(
                self._token_file,
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                mode=0o600,
            )
        except OSError as exc:
            self._fail(f'Cannot open token file: {exc}', exit_code=3)

        os.write(fd, token.encode('utf-8'))
        os.close(fd)

        self._token = token

    def validate_config_or_fail(self):
        """
        Validate the configuration (required elements are exist)

        If a missing required element is missing it fails (logs and SystemExit
        """
        self.debusine_url
        self.token
