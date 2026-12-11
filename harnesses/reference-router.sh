#!/usr/bin/env bash
# Trusted transport only. Generated Python goes to Docker over stdin.
set -euo pipefail
exec "${BENCH_PYTHON:?}" -I "${BENCH_ROOT:?}/bench/reference_router.py" "$@"
