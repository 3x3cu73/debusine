#!/bin/sh

set -e

# Create ~/.config/debusine/client/config.ini to connect to debusine-server
# available in localhost
# Create a new token and writes the config.ini

debusine_client_config_directory=~/.config/debusine/client
mkdir --parents "$debusine_client_config_directory"

user="test-user"
# shellcheck disable=SC2024
sudo -u debusine-server debusine-admin create_user "$user" email@example.com \
  > "$AUTOPKGTEST_TMP"/test-password.txt
token_client=$(sudo -u debusine-server debusine-admin create_token "$user")

cat << EOF > "$debusine_client_config_directory/config.ini"
[General]
default-server = integration-test

[server:integration-test]
api-url = https://$(hostname -f)/api
scope = debusine
token = $token_client
EOF

# Allow test user to add workflow templates
sudo -u debusine-server debusine-admin shell << EOF
from django.contrib.auth.models import Permission
from debusine.db.models import User
user = User.objects.get(username="$user")
permission = Permission.objects.get_by_natural_key(
    "add_workflowtemplate", "db", "workflowtemplate"
)
user.user_permissions.add(permission)
EOF
