#!/bin/sh
# Optional read-only check. Requires Apple Command Line Tools.
set -eu
cd "$(dirname "$0")"
d=$(mktemp -d)
trap 'rm -f "$d/health"; rmdir "$d"' EXIT
/usr/bin/clang health.c -framework IOKit -framework CoreFoundation -o "$d/health"
"$d/health"
