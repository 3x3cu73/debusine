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
from configparser import ConfigParser
from pathlib import Path


class ConfigHandler:
    """Handle debusine worker configuration file (.ini format) and token."""

    _default_directories = ['/etc/debusine/worker',
                            str(Path.home() / '.config/debusine/worker')]

    def __init__(self, force_config_directory=None,
                 stdout=sys.stdout, stderr=sys.stderr,
                 default_directories=None):
        """Initialize variables and reads the configuration file."""
        self._stdout = stdout
        self._stderr = stderr

        if default_directories:
            self._default_directories = default_directories

        self._configuration_directory = \
            self._choose_directory(force_directory=force_config_directory)

        self._active_configuration_file = \
            os.path.join(self._configuration_directory, 'config.ini')

        self._config = ConfigParser()
        self._config.read(self._active_configuration_file)

        self._token_file = os.path.join(self._configuration_directory,
                                        'token')

    def get_key(self, section, key):
        """Return @p key from @p section or aborts."""
        if not self._config.has_section(section):
            self._stderr.write(f'Missing section: [{section}]\n')
            sys.exit(1)

        value = self._config[section].get(key, None)
        if value is None:
            self._stderr.write(
                f'Missing required key "{key}" in section "{section}" '
                f'(using: {self._active_configuration_file})\n')
            sys.exit(1)

        return value

    def _choose_directory(self, *, force_directory=None):
        if force_directory:
            if os.path.isdir(force_directory):
                return force_directory
            else:
                self._stderr.write(f'Directory does not exist: '
                                   f'{force_directory}\n')
                sys.exit(1)
        else:
            for possible_directory in self._default_directories:
                if os.path.isdir(possible_directory):
                    return possible_directory

        self._stderr.write(f'Configuration directory cannot be found '
                           f'in {self._default_directories}\n')
        sys.exit(1)

    def read_token(self):
        """Read the token from the file. Check the permissions are correct.

        Aborts if the permissions are too open.
        """
        self._file_permissions_are_restricted_or_abort(self._token_file)

        try:
            with open(self._token_file) as f:
                return f.read()
        except FileNotFoundError:
            return None

    def _file_permissions_are_restricted_or_abort(self, file_path):
        try:
            valid = not bool(os.stat(file_path).st_mode & 0o077)
        except FileNotFoundError:
            # File is not found: the file permissions are not too open
            return

        if not valid:
            self._stderr.write(f'Permission too open for {file_path}. '
                               f'Make sure that the file is not accessible by '
                               f'group or others\n')
            sys.exit(2)

    def write_token(self, token):
        """Write @p token into the token file."""
        try:
            fd = os.open(self._token_file, os.O_WRONLY | os.O_CREAT, mode=0o600)
        except OSError as exc:
            self._stderr.write(f'Cannot open token file: {exc}\n')
            sys.exit(1)

        os.write(fd, token.encode('utf-8'))
        os.close(fd)
