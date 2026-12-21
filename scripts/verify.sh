#!/usr/bin/env bash
# Definition-of-Done gate. Run before claiming any task complete.
#
# Requires dev dependency group (ruff, mypy, import-linter, pytest, …):
#   uv sync --group dev
#
# Usage: ./scripts/verify.sh [--e2e]
set -euo pipefail
cd "$(dirname "$0")/.."

require_dev_tools() {
  local tool missing=()
  for tool in ruff mypy lint-imports; do
    if ! uv run --no-sync "$tool" --version &>/dev/null; then
      missing+=("$tool")
    fi
  done
  if ((${#missing[@]} > 0)); then
    echo "verify.sh: missing dev tools: ${missing[*]}" >&2
    echo "Run: uv sync --group dev" >&2
    exit 1
  fi
}

require_dev_tools
# Node too, when there is a frontend: a skipped check must not look like a pass.
if [[ -d web/ ]]; then
  ./scripts/harness/web_checks.sh --tools
fi

# The suite runs on PostgreSQL only (ADR-38). Unless KALETA_DB_URL names one,
# start the throwaway test server (podman or docker; data in tmpfs).
if [[ -z "${KALETA_DB_URL:-}" ]]; then
  echo "==> test database (./scripts/test_db.sh up)"
  ./scripts/test_db.sh up
fi

echo "==> ruff check"
uv run ruff check .
echo "==> ruff format"
uv run ruff format --check .
echo "==> mypy"
uv run mypy src/
echo "==> import-linter (architecture contracts)"
uv run lint-imports
if [[ -d web/ ]]; then
  ./scripts/harness/web_checks.sh
fi
echo "==> unit + integration tests (parallel, fast tier)"
uv run pytest tests/unit tests/integration -n auto -q -m "not slow"
# The slow tier holds a timing budget, so it runs without parallel load.
echo "==> unit + integration tests (slow tier, serial)"
uv run pytest tests/unit tests/integration -q -m slow
echo "==> spec coverage (BDD <-> tests)"
uv run python scripts/spec_coverage.py
echo "==> doc link checker"
uv run python scripts/check_doc_links.py
echo "==> SPDX headers (AGPL-3.0-or-later)"
uv run python scripts/check_spdx_headers.py
echo "==> harness tests (goal-mode hooks, critic, judge — no database, no model)"
# Every harness test works in tmp_path, so the files can run on four workers.
uv run pytest scripts/harness/tests -q -p no:cacheprovider -n 4

# E2e: explicit via --e2e, or FORCED when views/ or web/ changed (Working
# Agreement rule 8). `git status` also lists new files, as a new screen is.
RUN_E2E="${1:-}"
if [[ "$RUN_E2E" != "--e2e" ]] && [[ -n "$(git status --porcelain -- src/kaleta/views/ web/)" ]]; then
  echo "==> views/ or web/ changed since HEAD — e2e is mandatory (rule 8)"
  RUN_E2E="--e2e"
fi

if [[ "$RUN_E2E" == "--e2e" ]]; then
  # Four workers, each with its own app and database (<db>_gw<N>_e2e).
  # loadfile keeps a file's tests on one worker: some run in order or share a
  # module-scoped app. KALETA_E2E_WORKERS=0 runs serially (<db>_e2e), for
  # debugging and small machines; any other value goes to -n as is.
  e2e_workers="${KALETA_E2E_WORKERS:-4}"
  e2e_par=()
  if [[ "$e2e_workers" != 0 ]]; then
    e2e_par=(-n "$e2e_workers" --dist loadfile)
  fi
  echo "==> e2e (ephemeral instances, workers: ${e2e_workers})"
  uv run pytest tests/e2e/ -q -rfE "${e2e_par[@]+"${e2e_par[@]}"}"
fi

echo ""
echo "VERIFY OK$( [[ "$RUN_E2E" == "--e2e" ]] && echo " (incl. e2e)" )"
