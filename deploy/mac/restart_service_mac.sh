#!/usr/bin/env bash
set -euo pipefail

LABEL="com.family.smart.center-web"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
RUN_SCRIPT="${SCRIPT_DIR}/run_web.sh"
PLIST_DEST="${HOME}/Library/LaunchAgents/${LABEL}.plist"
LOG_DIR="${HOME}/Library/Logs/family-smart-center-web"
LIB_DIR="${SCRIPT_DIR}/lib"
if [[ -f "${LIB_DIR}/service_common.sh" ]]; then
  # shellcheck source=lib/service_common.sh
  source "${LIB_DIR}/service_common.sh"
fi

PORT="18024"
DO_FORCE=0

launchctl_user_domain() { echo "gui/$(id -u)"; }

is_port_listening() { lsof -ti tcp:"${PORT}" >/dev/null 2>&1; }

kill_port() {
  if declare -F kill_port_listeners >/dev/null; then
    kill_port_listeners "${PORT}"
    return 0
  fi
  local pids
  pids="$(lsof -ti tcp:"${PORT}" 2>/dev/null || true)"
  [[ -n "${pids}" ]] && kill ${pids} 2>/dev/null || true
}

restart_launchd() {
  local domain
  domain="$(launchctl_user_domain)"
  [[ ! -f "${PLIST_DEST}" ]] && return 1
  if ! launchctl print "${domain}/${LABEL}" &>/dev/null; then
    launchctl bootstrap "${domain}" "${PLIST_DEST}"
  fi
  launchctl kickstart -k "${domain}/${LABEL}" 2>/dev/null || launchctl bootstrap "${domain}" "${PLIST_DEST}"
  return 0
}

start_background() {
  mkdir -p "${LOG_DIR}"
  chmod +x "${RUN_SCRIPT}" 2>/dev/null || true
  export PORTAL_BIND="0.0.0.0"
  export PORT="${PORT}"
  nohup bash "${RUN_SCRIPT}" >> "${LOG_DIR}/stdout.log" 2>> "${LOG_DIR}/stderr.log" &
  disown $! 2>/dev/null || true
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --force) DO_FORCE=1; shift ;;
    --port)  PORT="${2:-18024}"; shift 2 ;;
    *) shift ;;
  esac
done

[[ ! -f "${APP_ROOT}/portal_server.py" ]] && { echo "错误: 未找到 portal_server.py" >&2; exit 1; }

if [[ "${DO_FORCE}" -eq 0 ]] && is_port_listening; then
  echo "门户已在运行: http://127.0.0.1:${PORT}"
  exit 0
fi

if [[ "${DO_FORCE}" -eq 1 ]]; then kill_port; fi

if [[ -f "${PLIST_DEST}" ]]; then
  restart_launchd || true
  sleep 2
fi

if ! is_port_listening; then
  echo "launchd 未监听端口，改用后台 run_web.sh 启动"
  kill_port
  start_background
  sleep 2
fi

if curl -sf --max-time 3 "http://127.0.0.1:${PORT}/" >/dev/null; then
  echo "OK: http://127.0.0.1:${PORT}"
  if declare -F show_listen_check >/dev/null; then
    show_listen_check "${PORT}"
  fi
else
  echo "ERROR: 启动失败，端口 ${PORT} 无响应" >&2
  if declare -F show_service_logs >/dev/null; then
    show_service_logs "${LOG_DIR}"
  fi
  echo "Try foreground: ${RUN_SCRIPT}" >&2
  exit 1
fi
