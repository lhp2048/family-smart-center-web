#!/usr/bin/env bash
# Linux: setup venv + systemd user service (auto Python 3.10+)
set -euo pipefail

SERVICE_NAME="family-smart-center-web"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
RUN_SCRIPT="${SCRIPT_DIR}/run_web.sh"
UNIT_DIR="${HOME}/.config/systemd/user"
UNIT_FILE="${UNIT_DIR}/${SERVICE_NAME}.service"
LIB_DIR="${SCRIPT_DIR}/lib"

_portal_python_candidates() {
  local c
  if [[ -n "${PYTHON_BIN:-}" ]]; then
    echo "${PYTHON_BIN}"
    return 0
  fi
  for c in python3.13 python3.12 python3.11 python3.10 python3; do
    echo "${c}"
  done
}

_portal_resolve_python() {
  local c bin
  PORTAL_BOOTSTRAP_PYTHON=""
  for c in $(_portal_python_candidates); do
    if [[ -x "${c}" ]]; then bin="${c}"
    elif command -v "${c}" >/dev/null 2>&1; then bin="$(command -v "${c}")"
    else continue; fi
    if "${bin}" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>/dev/null; then
      PORTAL_BOOTSTRAP_PYTHON="${bin}"
      PORTAL_BOOTSTRAP_VERSION="$("${bin}" --version 2>&1 | head -n 1)"
      return 0
    fi
  done
  echo "ERROR: Python 3.10+ required. Set PYTHON_BIN=python3.12" >&2
  return 1
}

_portal_venv_ok() {
  local py="${APP_ROOT}/.venv/bin/python"
  [[ -x "${py}" ]] || return 1
  "${py}" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>/dev/null
}

_portal_auto_setup_venv() {
  local py="${APP_ROOT}/.venv/bin/python"
  _portal_resolve_python || return 1
  if [[ -d "${APP_ROOT}/.venv" ]] && ! _portal_venv_ok; then
    echo "==> Removing old .venv (Python < 3.10)"
    rm -rf "${APP_ROOT}/.venv"
  fi
  if [[ ! -x "${py}" ]]; then
    echo "==> Creating venv: ${PORTAL_BOOTSTRAP_PYTHON} (${PORTAL_BOOTSTRAP_VERSION})"
    "${PORTAL_BOOTSTRAP_PYTHON}" -m venv "${APP_ROOT}/.venv"
  fi
  py="${APP_ROOT}/.venv/bin/python"
  "${py}" -m pip install -U pip -q
  "${py}" -m pip install -r "${APP_ROOT}/requirements.txt" -q
  (cd "${APP_ROOT}" && PORTAL_ROOT="${APP_ROOT}" "${py}" -c "import uvicorn; from server.main import app") || return 1
  echo "==> Python ready: $("${py}" --version 2>&1 | head -n 1)"
}

if [[ -f "${LIB_DIR}/service_common.sh" ]]; then
  # shellcheck source=lib/service_common.sh
  source "${LIB_DIR}/service_common.sh"
fi

DO_UNINSTALL=0
DO_STATUS=0
PORT="18024"
BIND="0.0.0.0"

usage() {
  sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --uninstall) DO_UNINSTALL=1; shift ;;
    --status)    DO_STATUS=1; shift ;;
    --port)      PORT="${2:-18024}"; shift 2 ;;
    --bind)      BIND="${2:-0.0.0.0}"; shift 2 ;;
    -h|--help)   usage; exit 0 ;;
    *) echo "unknown arg: $1" >&2; usage; exit 1 ;;
  esac
done

if [[ "$(uname -s)" == "Darwin" ]]; then
  echo "error: use scripts/install_service_mac.sh on macOS" >&2
  exit 1
fi

if [[ "${DO_STATUS}" -eq 1 ]]; then
  echo "App root: ${APP_ROOT}"
  echo "Unit: ${UNIT_FILE}"
  systemctl --user status "${SERVICE_NAME}.service" --no-pager 2>/dev/null || echo "not installed"
  _portal_venv_ok && "${APP_ROOT}/.venv/bin/python" --version || echo "venv not ready"
  exit 0
fi

if [[ "${DO_UNINSTALL}" -eq 1 ]]; then
  systemctl --user disable --now "${SERVICE_NAME}.service" 2>/dev/null || true
  rm -f "${UNIT_FILE}"
  systemctl --user daemon-reload
  echo "uninstalled ${SERVICE_NAME}"
  exit 0
fi

if [[ ! -f "${APP_ROOT}/portal_server.py" ]]; then
  echo "error: run from install dir with portal_server.py" >&2
  exit 1
fi

chmod +x "${RUN_SCRIPT}" "${SCRIPT_DIR}/start_service_linux.sh" "${SCRIPT_DIR}/restart_service_linux.sh" 2>/dev/null || true

_portal_auto_setup_venv || exit 1

if [[ -f "${LIB_DIR}/portal_env.sh" ]]; then
  # shellcheck source=lib/portal_env.sh
  source "${LIB_DIR}/portal_env.sh"
  portal_ensure_env "${APP_ROOT}" "${PORT}" "${BIND}"
fi

if declare -F kill_port_listeners >/dev/null; then
  kill_port_listeners "${PORT}"
fi

mkdir -p "${UNIT_DIR}"

cat > "${UNIT_FILE}" <<EOF
[Unit]
Description=Family Smart Center Web Portal
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=${APP_ROOT}
Environment=PORTAL_ROOT=${APP_ROOT}
Environment=PORT=${PORT}
Environment=PORTAL_BIND=${BIND}
ExecStart=/bin/bash ${RUN_SCRIPT}
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now "${SERVICE_NAME}.service"
sleep 2
if curl -sf "http://127.0.0.1:${PORT}/" >/dev/null 2>&1; then
  echo "OK: http://127.0.0.1:${PORT}/"
else
  echo "warn: port not ready, check: journalctl --user -u ${SERVICE_NAME} -n 50"
fi
echo "enable linger for boot without login: loginctl enable-linger \$USER"
if declare -F print_access_urls >/dev/null; then
  print_access_urls "${PORT}" "${BIND}"
fi
