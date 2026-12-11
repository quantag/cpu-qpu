#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
#
# QNative for PostgreSQL __MAJOR__ (__VERSION__, Linux __ARCH__): puts the extension's files into PostgreSQL's
# directories. Then, in each database, as a superuser: CREATE EXTENSION qnative;
# (a database that has an earlier version: ALTER EXTENSION qnative UPDATE;)
#
#   sudo ./install.sh                               the PostgreSQL __MAJOR__ of this system
#   sudo PG_CONFIG=/path/to/pg_config ./install.sh  another one
#   sudo ./install.sh --remove                      takes the files away (DROP EXTENSION qnative first)
set -e
major=__MAJOR__
here=$(cd "$(dirname "$0")" && pwd)
pg=${PG_CONFIG:-}
if [ -z "$pg" ]; then
    for c in "/usr/lib/postgresql/$major/bin/pg_config" "/usr/pgsql-$major/bin/pg_config" "$(command -v pg_config 2>/dev/null || true)"; do
        if [ -n "$c" ] && [ -x "$c" ]; then pg=$c; break; fi
    done
fi
if [ -z "$pg" ]; then
    echo "pg_config of PostgreSQL $major is not found: PG_CONFIG=/path/to/pg_config $0" >&2
    exit 1
fi
found=$("$pg" --version | sed 's/[^0-9]*\([0-9][0-9]*\).*/\1/')
if [ "$found" != "$major" ]; then
    echo "this package is for PostgreSQL $major, and $pg is PostgreSQL $found: take qnative-postgres-pg$found-linux-__ARCH__.tar.gz" >&2
    exit 1
fi
lib=$("$pg" --pkglibdir)
ext=$("$pg" --sharedir)/extension
if [ "${1:-}" = "--remove" ]; then
    rm -f "$lib/qnative.so" "$ext/qnative.control" "$ext"/qnative--*.sql
    echo "QNative for PostgreSQL $major is removed from $lib and $ext"
    exit 0
fi
if [ ! -w "$lib" ] || [ ! -w "$ext" ]; then
    echo "$lib and $ext cannot be written: sudo $0" >&2
    exit 1
fi
install -m 755 "$here/qnative.so" "$lib/qnative.so"
rm -f "$ext"/qnative--*.sql
install -m 644 "$here/qnative.control" "$here"/qnative--*.sql "$ext/"
missing=$(ldd "$lib/qnative.so" 2>/dev/null | grep "not found" || true)
if [ -n "$missing" ]; then
    echo "installed, but this system lacks a library that qnative.so needs:" >&2
    echo "$missing" >&2
    echo "on Debian and Ubuntu: apt install libcurl4" >&2
    exit 1
fi
echo "QNative for PostgreSQL $major is installed ($lib/qnative.so)."
echo "Now, in each database that should have the functions, as a superuser:  CREATE EXTENSION qnative;"
echo "In a database that has an earlier version of it:  ALTER EXTENSION qnative UPDATE;"
