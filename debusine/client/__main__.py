# Copyright 2022 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Debusine worker launcher."""

import argparse
import sys


def main(argv):
    """Run the debusine command line interface (main entry-point)"""
    parser = argparse.ArgumentParser(
        prog='debusine',
        description='Command line interface to interact with a debusine '
        'server.',
    )

    args = parser.parse_args(argv)  # noqa


def entry_point():  # pragma: no cover
    """Entry point for the packaging"""
    main(sys.argv[1:])


if __name__ == '__main__':
    entry_point()
