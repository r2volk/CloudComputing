#!/usr/bin/env bash
set -euo pipefail
umask 077

# Simple OS-independent scheduled loop for isolated tests / academic demos without browser dependency.
# Usage: INTERVAL_SECONDS=1800 MAX_RUNS=0 ./scripts/backup_scheduler_loop.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INTERVAL_SECONDS="${INTERVAL_SECONDS:-1800}"
MAX_RUNS="${MAX_RUNS:-0}"

count=0
while true; do
  "${SCRIPT_DIR}/run_scheduled_backup.sh"
  count=$((count + 1))
  if [[ "${MAX_RUNS}" -gt 0 && "${count}" -ge "${MAX_RUNS}" ]]; then
    break
  fi
  sleep "${INTERVAL_SECONDS}"
done
