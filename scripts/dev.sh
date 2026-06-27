#!/usr/bin/env bash
# 本地开发：自动 venv、释放端口、热重载（默认 :18024，直接读 public/ + server/）
# 用法: ./scripts/dev.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEB_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ROOT="${WEB_ROOT}"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-18024}"

if [[ ! -x "${WEB_ROOT}/.venv/bin/python" ]]; then
  echo "[.venv 不存在] 正在初始化..."
  "${SCRIPT_DIR}/setup_venv.sh"
fi

# shellcheck source=/dev/null
source "${WEB_ROOT}/.venv/bin/activate"
pip install -r "${WEB_ROOT}/requirements.txt" -q

pids="$(lsof -ti "tcp:${PORT}" 2>/dev/null || true)"
if [[ -n "${pids}" ]]; then
  echo "停止占用端口 ${PORT} 的进程: ${pids}"
  kill ${pids} 2>/dev/null || true
fi

export PORTAL_ROOT="${ROOT}"
export PORTAL_DEV=1
export PYTHONUNBUFFERED=1

echo "========================================"
echo "Family Smart Center Web Portal [DEV]"
echo "服务根目录: ${ROOT}"
echo "静态页面:   ${ROOT}/public/"
echo "地址: http://${HOST}:${PORT}/"
echo "安装升级: http://${HOST}:${PORT}/deploy.html"
echo "修改 public/ 或 server/ 后自动重载"
echo "若页面仍是旧版，请确认未从其他已安装目录启动 :${PORT}"
echo "按 Ctrl+C 停止"
echo "========================================"

exec python "${WEB_ROOT}/scripts/run_dev.py"
