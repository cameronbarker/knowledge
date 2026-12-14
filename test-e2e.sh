#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"
exec python3 -B -u -m tests.e2e "$@"
