#!/usr/bin/env bash
set -euo pipefail
umask 077

cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [[ -d .python_packages/lib/site-packages ]]; then
  export PYTHONPATH="$PWD/.python_packages/lib/site-packages${PYTHONPATH:+:$PYTHONPATH}"
fi

serve=(python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --workers 1)
if [[ "${AZURE_BACKUP_SCHEDULER:-false}" != true ]]; then
  exec "${serve[@]}"
fi

# Keep the job in the web container. API and job use the same upload directory and flock.
(
  interval=1800
  while true; do
    now=$(date +%s)
    sleep "$((interval - now % interval))"
    if ! python -m backend.scripts.azure_backup; then
      printf '%s\n' '{"event":"backup_scheduler_job_failed"}'
    fi
  done
) &
scheduler_pid=$!

"${serve[@]}" &
server_pid=$!
trap 'kill "$server_pid" "$scheduler_pid" 2>/dev/null || true' EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
wait -n "$server_pid" "$scheduler_pid"
