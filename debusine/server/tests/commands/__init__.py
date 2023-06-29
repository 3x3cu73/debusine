# Copyright 2023 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Unit tests for the management commands."""

import io
from typing import Tuple, Union

from django.core.management import call_command as django_call_command


def call_command(
    cmd: str, *args: str, verbosity: int = 0
) -> Tuple[str, str, Union[int, str]]:
    """
    Call command cmd with arguments.

    Capture SystemExit's code.

    Return tuple with:
    - stdout's of the command
    - stderr's of the command
    - exit_code of the command or the string "command did not raise SystemExit \
      or call sys.exit"
    """
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = "command did not raise SystemExit or call sys.exit"

    try:
        django_call_command(
            cmd, *args, verbosity=verbosity, stdout=stdout, stderr=stderr
        )
    except SystemExit as exc:
        exit_code = exc.code

    return stdout.getvalue(), stderr.getvalue(), exit_code
