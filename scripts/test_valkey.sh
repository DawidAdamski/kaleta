#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# A throwaway Valkey for tests that need a real Redis-protocol server shared by
# several processes (tests/replicas/).
#
#   ./scripts/test_valkey.sh up            start it (idempotent) and wait until it answers
#   ./scripts/test_valkey.sh down          remove it — nothing is kept
#   ./scripts/test_valkey.sh url           print the KALETA_REDIS_URL it serves
#   ./scripts/test_valkey.sh run CMD...    start it if needed, run CMD with KALETA_REDIS_URL set
#
# valkey:8-alpine under podman (or docker) on 127.0.0.1:56379, persistence off.
# An explicit KALETA_REDIS_URL in the environment wins over the container: the
# CI `valkey` job brings its own server.
set -euo pipefail

NAME="${KALETA_TEST_VALKEY_CONTAINER:-kaleta-testvalkey}"
PORT="${KALETA_TEST_VALKEY_PORT:-56379}"
IMAGE="docker.io/valkey/valkey:8-alpine"
URL="redis://127.0.0.1:${PORT}/0"

engine() {
  if command -v podman >/dev/null 2>&1; then
    echo podman
  elif command -v docker >/dev/null 2>&1; then
    echo docker
  else
    echo "test_valkey.sh: neither podman nor docker is installed" >&2
    exit 1
  fi
}

up() {
  local ce
  ce="$(engine)"
  if [[ "$("$ce" ps --filter "name=^${NAME}$" --format '{{.Names}}')" != "$NAME" ]]; then
    "$ce" rm -f "$NAME" >/dev/null 2>&1 || true
    "$ce" run -d --name "$NAME" -p "127.0.0.1:${PORT}:6379" "$IMAGE" \
      valkey-server --save "" --appendonly no >/dev/null
  fi
  for _ in $(seq 1 60); do
    if "$ce" exec "$NAME" valkey-cli ping >/dev/null 2>&1; then
      echo "$URL"
      return 0
    fi
    sleep 0.5
  done
  echo "test_valkey.sh: $NAME did not become ready" >&2
  exit 1
}

down() {
  local ce
  ce="$(engine)"
  "$ce" rm -f "$NAME" >/dev/null 2>&1 || true
}

case "${1:-}" in
  up) up ;;
  down) down ;;
  url) echo "$URL" ;;
  run)
    shift
    if [[ $# -eq 0 ]]; then
      echo "usage: $0 run CMD..." >&2
      exit 2
    fi
    if [[ -z "${KALETA_REDIS_URL:-}" ]]; then
      KALETA_REDIS_URL="$(up)"
      export KALETA_REDIS_URL
    fi
    exec "$@"
    ;;
  *)
    echo "usage: $0 {up|down|url|run CMD...}" >&2
    exit 2
    ;;
esac
