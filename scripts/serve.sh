#!/usr/bin/env bash
# 本地启动门户（默认 dist/，无热重载；开发请用 ./scripts/dev.sh）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEB_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ROOT="${1:-${WEB_ROOT}/dist}"
HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-18024}"

if [[ ! -f "${ROOT}/portal_server.py" ]]; then
  ROOT="${WEB_ROOT}"
fi

if [[ ! -f "${ROOT}/portal_server.py" ]]; then
  echo "未找到 portal_server.py，正在构建 dist..."
  "${SCRIPT_DIR}/build.sh"
  ROOT="${WEB_ROOT}/dist"
fi

if [[ ! -x "${WEB_ROOT}/.venv/bin/python" ]]; then
  "${SCRIPT_DIR}/setup_venv.sh"
fi

# shellcheck source=/dev/null
source "${WEB_ROOT}/.venv/bin/activate"
pip install -r "${WEB_ROOT}/requirements.txt" -q

export PORTAL_ROOT="${ROOT}"
echo "门户服务: http://${HOST}:${PORT}/"
echo "根目录: ${ROOT}"
exec python "${WEB_ROOT}/portal_server.py" \
  --host "${HOST}" \
  --port "${PORT}" \
  --root "${ROOT}"
