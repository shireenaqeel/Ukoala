#!/bin/sh
# The volume is mounted owned by root; hand it to the app user, then drop root.
set -e
chown -R koala:koala /data
# Postgres looks for certificates in $HOME; root's home is unreadable after the switch.
export HOME=/home/koala
exec setpriv --reuid=koala --regid=koala --init-groups "$@"
