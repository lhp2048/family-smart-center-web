#!/usr/bin/env bash
# Linux: start portal (used by systemd / manual)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [[ ! -f "${APP_ROOT}/portal_server.py" ]]; then
  echo "error: portal_server.py not found in ${APP_ROOT}" >&2
  exit 1
fi

if [[ -f "${APP_ROOT}/scripts/lib/portal_env.sh" ]]; then
  # shellcheck source=lib/portal_env.sh
  source "${APP_ROOT}/scripts/lib/portal_env.sh"
  portal_load_dotenv "${APP_ROOT}"
fi

HOST="${HOST:-${PORTAL_BIND:-0.0.0.0}}"
PORT="${PORT:-18024}"
PYTHON="python3"
if [[ -x "${APP_ROOT}/.venv/bin/python" ]]; then
  PYTHON="${APP_ROOT}/.venv/bin/python"
fi

export PORTAL_ROOT="${APP_ROOT}"
cd "${APP_ROOT}"
exec "${PYTHON}" portal_server.py --host "${HOST}" --port "${PORT}" --root "${APP_ROOT}"
