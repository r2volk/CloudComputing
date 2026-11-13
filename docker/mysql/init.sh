#!/bin/bash
set -eu
# Only generated identifiers and usernames, never arbitrary SQL fragments.
[[ "$MYSQL_TENANT_PREFIX" =~ ^[a-z][a-z0-9_]+_$ ]] || exit 1
[[ "$MYSQL_USER" =~ ^[a-zA-Z0-9_]+$ ]] || exit 1
escaped_prefix=${MYSQL_TENANT_PREFIX//_/\\_}
MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql --protocol=socket -u root <<SQL
GRANT ALL PRIVILEGES ON \`${escaped_prefix}%\`.* TO '${MYSQL_USER}'@'%';
SQL
