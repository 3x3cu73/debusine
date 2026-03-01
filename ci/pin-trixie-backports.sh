#!/bin/sh

set -e

# Ensure that recent versions of important dependencies will be installed from
# trixie-backports. This is a no-op if trixie-backports isn't in the APT
# sources.
cat >/etc/apt/preferences.d/99backports <<EOT
Package: python3-django-cte
Pin: release n=trixie-backports
Pin-Priority: 900
EOT
