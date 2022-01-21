# Copyright 2021-2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine worker launcher."""

import argparse
import asyncio
import sys

from debusine.worker import Worker
from debusine.worker.config import ConfigHandler


def main(argv):
    """Run the debusine-worker command (main entry-point)"""
    config_paths = ', '.join(ConfigHandler.default_directories)
    parser = argparse.ArgumentParser(
        prog='debusine-worker',
        description=f'Start Debusine worker process: register if needed and '
        f'connects to the server. The configuration is searched in '
        f'the files config.ini and token in the '
        f'directories {config_paths})',
    )

    args = parser.parse_args(argv)  # noqa
    worker = Worker()
    asyncio.run(worker.main())


def entry_point():  # pragma: no cover
    """Entry point for the packaging"""
    main(sys.argv[1:])


if __name__ == '__main__':
    entry_point()
