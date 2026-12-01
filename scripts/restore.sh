#!/usr/bin/env sh
set -eu
if [ "$#" -ne 1 ]; then echo "Usage: $0 backup.dump"; exit 2; fi
pg_restore --clean --if-exists --no-owner -d "${PGDATABASE:-airport}" "$1"
