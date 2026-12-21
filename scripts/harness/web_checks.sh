#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# The frontend's part of ./scripts/verify.sh, for the single-page app in web/.
#
#   scripts/harness/web_checks.sh           install from the lockfile, then every check
#   scripts/harness/web_checks.sh --tools   only: are node and npm here?
#
# The checks do not depend on each other, so they run at the same time. Each
# writes to its own log; the logs of the failed ones are printed at the end.
set -euo pipefail
cd "$(dirname "$0")/../../web"

for tool in node npm; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "verify.sh: $tool is missing, and web/ cannot be checked without it." >&2
    echo "Install Node.js 24 or newer (https://nodejs.org), then run verify.sh again." >&2
    exit 1
  fi
done
if [[ "${1:-}" == "--tools" ]]; then exit 0; fi

echo "==> web/: npm ci"
npm ci --no-audit --no-fund

# generate:check regenerates the API client and compares it with the committed one.
checks=(generate:check typecheck lint format:check test)
echo "==> web/: ${checks[*]} (at the same time)"
logs="$(mktemp -d)"
trap 'rm -rf "$logs"' EXIT
pids=()
for check in "${checks[@]}"; do
  npm run "$check" >"$logs/$check" 2>&1 &
  pids+=("$!")
done

failed=()
for i in "${!checks[@]}"; do
  if wait "${pids[$i]}"; then
    echo "ok: npm run ${checks[$i]}"
  else
    failed+=("${checks[$i]}")
  fi
done
if ((${#failed[@]} > 0)); then
  for check in "${failed[@]}"; do
    echo "---- npm run $check"
    cat "$logs/$check"
  done
  echo "web/ checks failed: ${failed[*]}" >&2
  exit 1
fi
