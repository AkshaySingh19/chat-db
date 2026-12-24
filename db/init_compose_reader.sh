#!/bin/sh
# First-time init for compose.yaml: create the read-only reader role inside chinook.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname chinook -f /sql/create_reader.sql
