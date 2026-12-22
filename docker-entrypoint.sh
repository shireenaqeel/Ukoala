#!/bin/sh
# The volume is mounted owned by root; hand it to the app user, then drop root.
set -e
chown -R koala:koala /data
exec setpriv --reuid=koala --regid=koala --init-groups "$@"
