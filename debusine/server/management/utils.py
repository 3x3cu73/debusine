# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Utility methods used by management."""


import csv


def print_tokens(stdout, tokens, *, verbose):
    """Print @p tokens to @p stdout. If @p verbose prints the total number."""
    csvwriter = csv.writer(stdout, delimiter=' ')

    for token in tokens.order_by('owner'):
        created_at = token.created_at.isoformat()
        csvwriter.writerow([token.key,
                            token.owner,
                            created_at,
                            token.comment])

    if verbose:
        stdout.write()
        stdout.write(f'Number of tokens: {len(tokens)}')
