#!/usr/bin/env bash
# Runs all three checks even when one fails, then reports each; exit 1 if any failed.
set -uo pipefail
cd "$(dirname "$0")/.."
fail=()
(cd backend && ../.venv/bin/python -m pytest -q tests) || fail+=(pytest)
(cd frontend && npx tsc --noEmit -p .) || fail+=(tsc)
(cd backend && ../.venv/bin/python -m dfc accuracy) || fail+=(accuracy)
if ((${#fail[@]})); then echo "FAILED: ${fail[*]}" >&2; exit 1; fi
echo "all checks passed"
