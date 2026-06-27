#!/usr/bin/env bash
# 家庭智能中心 Web 门户 — launchd / 前台启动（部署默认监听 0.0.0.0 供局域网访问）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [[ ! -f "${APP_ROOT}/portal_server.py" ]]; then
  echo "错误: 未找到 ${APP_ROOT}/portal_server.py" >&2
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "错误: 未找到 python3" >&2
  exit 1
fi

# Deploy: load .env defaults, then start portal
if [[ -f "${APP_ROOT}/scripts/lib/portal_env.sh" ]]; then
  # shellcheck source=lib/portal_env.sh
  source "${APP_ROOT}/scripts/lib/portal_env.sh"
  portal_load_dotenv "${APP_ROOT}"
fi

HOST="${HOST:-${PORTAL_BIND:-0.0.0.0}}"
PORT="${PORT:-18024}"
PYTHON="${APP_ROOT}/.venv/bin/python"
if [[ ! -x "${PYTHON}" ]]; then
  PYTHON="$(command -v python3)"
fi
if [[ ! -x "${PYTHON}" ]]; then
  echo "错误: 未找到 python，请先 ./service.sh install" >&2
  exit 1
fi

export PORTAL_ROOT="${APP_ROOT}"
cd "${APP_ROOT}"
exec "${PYTHON}" portal_server.py --host "${HOST}" --port "${PORT}" --root "${APP_ROOT}"
