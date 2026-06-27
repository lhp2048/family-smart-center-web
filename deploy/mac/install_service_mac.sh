#!/usr/bin/env bash
# macOS：安装家庭智能中心 Web 门户为 launchd 服务
# install 会自动：选 Python 3.10+ → 重建 .venv → 装依赖 → 注册 launchd → 验证端口
set -euo pipefail

LABEL="com.family.smart.center-web"
LEGACY_LABELS=("com.familybot.web-portal")
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PLIST_DEST="${HOME}/Library/LaunchAgents/${LABEL}.plist"
LOG_DIR="${HOME}/Library/Logs/family-smart-center-web"
PYTHON="${APP_ROOT}/.venv/bin/python"
LIB_DIR="${SCRIPT_DIR}/lib"

# --- 内嵌 Python/venv 处理（不依赖外部 lib，zip 解压即可用）---
_portal_python_candidates() {
  local c
  if [[ -n "${PYTHON_BIN:-}" ]]; then
    echo "${PYTHON_BIN}"
    return 0
  fi
  for c in \
    python3.13 python3.12 python3.11 python3.10 \
    /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 \
    /opt/homebrew/bin/python3.11 /opt/homebrew/bin/python3.10 \
    /usr/local/bin/python3.13 /usr/local/bin/python3.12 \
    /usr/local/bin/python3.11 /usr/local/bin/python3.10 \
    /Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 \
    /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 \
    /Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11 \
    /Library/Frameworks/Python.framework/Versions/3.10/bin/python3.10; do
    echo "${c}"
  done
}

_portal_resolve_python() {
  local c bin
  PORTAL_BOOTSTRAP_PYTHON=""
  for c in $(_portal_python_candidates); do
    if [[ -x "${c}" ]]; then
      bin="${c}"
    elif command -v "${c}" >/dev/null 2>&1; then
      bin="$(command -v "${c}")"
    else
      continue
    fi
    if "${bin}" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>/dev/null; then
      PORTAL_BOOTSTRAP_PYTHON="${bin}"
      PORTAL_BOOTSTRAP_VERSION="$("${bin}" --version 2>&1 | head -n 1)"
      return 0
    fi
  done
  echo "ERROR: 需要 Python 3.10+。本机可用:" >&2
  for c in python3.13 python3.12 python3.11 python3.10 python3 python3.9; do
    command -v "${c}" >/dev/null 2>&1 && echo "  ${c}: $(${c} --version 2>&1 | head -n 1)" >&2
  done
  echo "可指定: PYTHON_BIN=python3.12 ./service.sh install" >&2
  return 1
}

_portal_venv_ok() {
  local py="${APP_ROOT}/.venv/bin/python"
  [[ -x "${py}" ]] || return 1
  "${py}" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>/dev/null
}

_portal_auto_setup_venv() {
  local py="${APP_ROOT}/.venv/bin/python"
  if ! _portal_resolve_python; then
    return 1
  fi
  if [[ -d "${APP_ROOT}/.venv" ]] && ! _portal_venv_ok; then
    echo "==> 删除旧 .venv（Python 版本过低，需 >= 3.10）"
    rm -rf "${APP_ROOT}/.venv"
  fi
  if [[ ! -x "${py}" ]]; then
    echo "==> 创建虚拟环境"
    echo "    ${PORTAL_BOOTSTRAP_PYTHON}"
    echo "    ${PORTAL_BOOTSTRAP_VERSION}"
    "${PORTAL_BOOTSTRAP_PYTHON}" -m venv "${APP_ROOT}/.venv"
  else
    echo "==> 使用已有 .venv"
    echo "    ${py} ($("${py}" --version 2>&1 | head -n 1))"
  fi
  py="${APP_ROOT}/.venv/bin/python"
  echo "==> 安装依赖"
  "${py}" -m pip install -U pip -q
  "${py}" -m pip install -r "${APP_ROOT}/requirements.txt" -q
  echo "==> 验证服务可导入"
  (cd "${APP_ROOT}" && PORTAL_ROOT="${APP_ROOT}" "${py}" -c "import uvicorn; from server.main import app") || {
    echo "ERROR: 服务启动检查失败，见上方报错" >&2
    return 1
  }
  PYTHON="${py}"
  export PYTHON
  echo "==> Python 就绪: $("${py}" --version 2>&1 | head -n 1)"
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

launchctl_user_domain() {
  echo "gui/$(id -u)"
}

launchctl_load() {
  local domain
  domain="$(launchctl_user_domain)"
  if launchctl print "${domain}/${LABEL}" &>/dev/null; then
    launchctl bootout "${domain}" "${PLIST_DEST}" 2>/dev/null || true
  fi
  launchctl bootstrap "${domain}" "${PLIST_DEST}"
  launchctl kickstart -k "${domain}/${LABEL}" 2>/dev/null || true
}

launchctl_unload() {
  local domain
  domain="$(launchctl_user_domain)"
  launchctl bootout "${domain}" "${PLIST_DEST}" 2>/dev/null || true
}

wait_for_port() {
  local port="$1"
  local i
  for i in $(seq 1 20); do
    if curl -sf --max-time 2 "http://127.0.0.1:${port}/" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  return 1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --uninstall) DO_UNINSTALL=1; shift ;;
    --status)    DO_STATUS=1; shift ;;
    --port)      PORT="${2:-18024}"; shift 2 ;;
    --bind)      BIND="${2:-0.0.0.0}"; shift 2 ;;
    -h|--help)   usage; exit 0 ;;
    *) echo "未知参数: $1" >&2; usage; exit 1 ;;
  esac
done

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "错误: 此脚本仅适用于 macOS" >&2
  exit 1
fi

if [[ "${DO_STATUS}" -eq 1 ]]; then
  domain="$(launchctl_user_domain)"
  echo "应用目录: ${APP_ROOT}"
  echo "Plist: ${PLIST_DEST}"
  [[ -f "${PLIST_DEST}" ]] && echo "已安装: 是" || echo "已安装: 否"
  if launchctl print "${domain}/${LABEL}" &>/dev/null; then
    launchctl print "${domain}/${LABEL}" | sed -n '1,25p'
  else
    echo "运行状态: 未加载"
  fi
  _portal_venv_ok && echo "venv: $("${APP_ROOT}/.venv/bin/python" --version 2>&1)" || echo "venv: 未就绪或版本 < 3.10"
  if declare -F show_listen_check >/dev/null; then
    show_listen_check "${PORT}"
  else
    lsof -nP -iTCP:"${PORT}" -sTCP:LISTEN 2>/dev/null || echo "No listener on port ${PORT}"
  fi
  if declare -F show_service_logs >/dev/null; then
    show_service_logs "${LOG_DIR}"
  fi
  exit 0
fi

if [[ "${DO_UNINSTALL}" -eq 1 ]]; then
  launchctl_unload
  rm -f "${PLIST_DEST}"
  if declare -F kill_port_listeners >/dev/null; then
    kill_port_listeners "${PORT}"
  fi
  echo "已卸载 ${LABEL}"
  exit 0
fi

if [[ ! -f "${APP_ROOT}/portal_server.py" ]]; then
  echo "错误: 请在安装目录内执行（需 portal_server.py）" >&2
  exit 1
fi

chmod +x "${SCRIPT_DIR}/run_web.sh" "${SCRIPT_DIR}/start_service_mac.sh" \
  "${SCRIPT_DIR}/restart_service_mac.sh" "${SCRIPT_DIR}/stop_service_mac.sh" 2>/dev/null || true

_portal_auto_setup_venv || exit 1

if [[ -f "${LIB_DIR}/portal_env.sh" ]]; then
  # shellcheck source=lib/portal_env.sh
  source "${LIB_DIR}/portal_env.sh"
  portal_ensure_env "${APP_ROOT}" "${PORT}" "${BIND}"
fi

if declare -F kill_port_listeners >/dev/null; then
  kill_port_listeners "${PORT}"
fi

if declare -F remove_legacy_launchd_labels >/dev/null; then
  remove_legacy_launchd_labels "${LEGACY_LABELS[@]}"
fi

mkdir -p "${LOG_DIR}" "${HOME}/Library/LaunchAgents"
: > "${LOG_DIR}/stdout.log"
: > "${LOG_DIR}/stderr.log"

cat > "${PLIST_DEST}" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>${PYTHON}</string>
        <string>${APP_ROOT}/portal_server.py</string>
        <string>--host</string>
        <string>${BIND}</string>
        <string>--port</string>
        <string>${PORT}</string>
        <string>--root</string>
        <string>${APP_ROOT}</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${APP_ROOT}</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>${LOG_DIR}/stdout.log</string>
    <key>StandardErrorPath</key>
    <string>${LOG_DIR}/stderr.log</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/usr/local/bin:/usr/bin:/bin:/opt/homebrew/bin</string>
        <key>PORTAL_ROOT</key>
        <string>${APP_ROOT}</string>
    </dict>
</dict>
</plist>
EOF

echo "==> 注册 launchd 服务"
launchctl_load

if wait_for_port "${PORT}"; then
  echo "本机访问正常: http://127.0.0.1:${PORT}/"
else
  echo "错误: 服务未在端口 ${PORT} 监听" >&2
  if declare -F show_service_logs >/dev/null; then
    show_service_logs "${LOG_DIR}"
  else
    tail -n 20 "${LOG_DIR}/stderr.log" 2>/dev/null || true
  fi
  exit 1
fi

if declare -F print_access_urls >/dev/null; then
  print_access_urls "${PORT}" "${BIND}"
fi
if declare -F verify_lan_access >/dev/null; then
  verify_lan_access "${PORT}" "${BIND}" || true
fi
