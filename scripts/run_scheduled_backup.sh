#!/usr/bin/env bash
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_BIN="${BACKUP_PYTHON_BIN:-${PROJECT_DIR}/.venv-mysql/bin/python}"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="${PROJECT_DIR}/.venv/bin/python"
fi

cd "${PROJECT_DIR}"
exec "${PYTHON_BIN}" -m backend.scripts.backup_cli run --trigger scheduled --actor scheduler --apply-retention
