#!/bin/sh

set -e

verify_minimum_package_version() {
    package_name="$1"
    minimum_version=$(
	sed -Ene 's/.*# deb: //p' setup.cfg |
	awk "/$package_name >=/ { print \$3 }"
    )
    if [ -z "$minimum_version" ]; then
	return
    fi

    installed_version=$(dpkg-query -W -f'${Version}' "$package_name")

    if dpkg --compare-versions "$installed_version" lt "$minimum_version"; then
        echo "ERROR: you need $package_name >= $minimum_version" >&2
        exit 1
    else
	echo "INFO: you have $package_name $installed_version >= $minimum_version"
    fi
}

if [ -e debusine/project/settings/local.py ]; then
    echo "ERROR: You already have a configuration file (debusine/project/settings/local.py)" >&2
    exit 1
fi

if [ -e data/debusine.sqlite ]; then
    echo "ERROR: You already have a database file (data/debusine.sqlite)" >&2
    exit 1
fi

if [ ! -e debusine/project/settings/local.py.sample ]; then
    echo "ERROR: are you at the root of the debusine repository?" >&2
    echo "USAGE: ./bin/$0"
    exit 1
fi

echo ">>> Ensuring we have the required packages"
packages="chromium-driver postgresql"
packages="$packages $(sed -Ene 's/.*# deb: (\S*).*/\1/p' setup.cfg)"

if ! dpkg-query -W $packages >/dev/null; then
    echo ">>> Installing the required packages with “sudo apt install”"
    sudo apt install $packages
fi

for package in $packages; do
    minver=$(sed -Ene "s/.*# deb: $package >= //p" setup.cfg)
    if [ -n "$minver" ]; then
	verify_minimum_package_version $package $minver
    fi
done

echo ">>> Installing a configuration file"
cp debusine/project/settings/local.py.sample debusine/project/settings/local.py

echo ">>> Configuring postgresql user and databases"
sudo -u postgres createuser -d $USER || true
if ! sudo -u postgres psql -A -l | grep -q '^debusine|'; then
    sudo -u postgres createdb -O $USER -E UTF8 debusine
fi
