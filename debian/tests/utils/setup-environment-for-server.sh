#!/bin/sh

# Script used by autopkgtest to setup the required environment

set -eu

echo "In setup-environment-for-server.sh"

echo "deb http://deb.debian.org/debian bullseye-backports main contrib" > /etc/apt/sources.list.d/bullseye-backports.list
apt-get update
apt-get -y install python3-django/bullseye-backports postgresql redis-server
service postgresql start || true
service redis-server start
su - postgres -c "createuser -d root" || true

