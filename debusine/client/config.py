# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Config reader for the debusine clients."""
import sys
from configparser import ConfigParser
from pathlib import Path


class ConfigHandler(ConfigParser):
    """ConfigHandler for the configuration (.ini file) of the Client.

    If the configuration file is not valid it writes an error message
    to stderr and aborts (exit_code=2).
    """

    default_file_path = Path.home() / Path('.config/debusine/client/config.ini')

    def __init__(
        self,
        *,
        config_file_path=default_file_path,
        stdout=sys.stdout,
        stderr=sys.stderr,
    ):
        """
        Initialize variables and reads the configuration file.

        Aborts if the configuration file cannot be read.
        """
        super().__init__()

        self._stdout = stdout
        self._stderr = stderr

        self._config_file_path = config_file_path

        if not self.read(self._config_file_path):
            self._fail(f'Cannot read {self._config_file_path} .')

    def _fail(self, message):
        """Write message to self._stderr and aborts with exit code 2"""
        self._stderr.write(message + "\n")
        sys.exit(2)

    def default_server_name(self):
        """Return default server name or aborts"""
        if 'General' not in self:
            self._fail(
                f'[General] section and default-server key must exist '
                f'in {self._config_file_path} to use the default server. '
                f'Add them or specify the server in the command line.'
            )

        if 'default-server' not in self['General']:
            self._fail(
                f'default-server key must exist in [General] in '
                f'{self._config_file_path} . Add it or specify the server '
                f'in the command line.'
            )

        return self['General']['default-server']

    def default_server_configuration(self):
        """Return default server configuration or aborts"""
        default_server_name = self.default_server_name()
        return self.server_configuration(default_server_name)

    def server_configuration(self, server_name):
        """Return configuration for server_name or aborts"""
        section_name = f'server:{server_name}'

        if section_name not in self:
            self._fail(
                f'[{section_name}] section not found '
                f'in {self._config_file_path} .'
            )

        server_configuration = self[section_name]
        self._ensure_server_configuration(server_configuration, section_name)

        return server_configuration

    def _ensure_server_configuration(
        self, server_configuration, server_section_name
    ):
        """Check the keys for server_section_name. Aborts if there are errors"""
        keys = ('url', 'token')

        missing_keys = keys - server_configuration.keys()

        if len(missing_keys) > 0:
            missing_keys = ', '.join(sorted(missing_keys))
            self._fail(
                f'Missing required keys in the section '
                f'[{server_section_name}]: {missing_keys} in '
                f'{self._config_file_path} .'
            )

        extra_keys = server_configuration.keys() - keys

        if len(extra_keys) > 0:
            extra_keys = ', '.join(sorted(extra_keys))
            self._fail(
                f'Invalid keys in the section '
                f'[{server_section_name}]: {extra_keys} in '
                f'{self._config_file_path} .'
            )

        return True
