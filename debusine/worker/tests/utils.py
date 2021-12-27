# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Util methods used by the tests."""

import os
import tempfile
from configparser import ConfigParser

from debusine.worker.config import ConfigHandler


def configuration_temp_directory(config: dict, default_section):
    """
    Create a temp directory with a config.ini file inside.

    The config.ini file contains a 'General' section with the key-values
    of @p configuration.

    Caller needs to delete the directory when finished.
    """
    temp_directory = tempfile.mkdtemp()
    config_file_name = os.path.join(temp_directory, 'config.ini')
    with open(config_file_name, 'w') as config_file:
        config_writer = ConfigParser()
        config_writer[default_section] = config

        config_writer.write(config_file)

    return temp_directory


def temp_configuration(configuration, default_section='General'):
    """
    Return a tuple with a ConfigHandler and directory path.

    The ConfigHandler's file contains a `General` section
    with @p configuration.

    Caller needs to delete the directory when finished.
    """
    temp_directory = configuration_temp_directory(
        configuration, default_section
    )

    return ConfigHandler(directories=[temp_directory]), temp_directory
