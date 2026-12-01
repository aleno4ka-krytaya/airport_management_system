#!/usr/bin/env sh
set -eu
: "${PGHOST:=localhost}" "${PGUSER:=airport}" "${PGDATABASE:=airport}"
mkdir -p backups
pg_dump -Fc -f "backups/airport_$(date +%Y%m%d_%H%M%S).dump"
