# Copyright 2021 The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""Utility methods used in management module."""

from tabulate import tabulate


def print_tokens(output_file, tokens):
    """Print tokens (table formatted) to output_file."""
    headers = ['Token', 'Owner', 'Created', 'Enabled', 'Comment']
    table = []

    for token in tokens.order_by('owner'):
        table.append(
            [
                token.key,
                token.owner,
                token.created_at.isoformat(),
                token.enabled,
                token.comment,
            ]
        )

    output_file.write(tabulate(table, headers))
    output_file.write()
    output_file.write(f'Number of tokens: {len(tokens)}')


def print_workers(output_file, workers):
    """Print workers (table formatted) to output_file."""
    headers = ['Name', 'Registered', 'Connected', 'Token', 'Enabled']
    table = []

    for worker in workers.order_by('registered_at'):
        registered_at = worker.registered_at.isoformat()
        connected_at = (
            worker.connected_at.isoformat() if worker.connected_at else '-'
        )
        token = worker.token
        table.append(
            [worker.name, registered_at, connected_at, token.key, token.enabled]
        )

    output_file.write(tabulate(table, headers))
    output_file.write()
    output_file.write(f'Number of workers: {len(workers)}')
