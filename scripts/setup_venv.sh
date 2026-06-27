#!/usr/bin/env bash
# 创建 family_smart_center_web 虚拟环境并安装依赖（自动选择 Python 3.10+）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEB_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

_resolve_lib() {
  if [[ -f "${WEB_ROOT}/deploy/lib/resolve_python.sh" ]]; then
    echo "${WEB_ROOT}/deploy/lib/resolve_python.sh"
  elif [[ -f "${SCRIPT_DIR}/lib/resolve_python.sh" ]]; then
    echo "${SCRIPT_DIR}/lib/resolve_python.sh"
  else
    echo ""
  fi
}

LIB="$(_resolve_lib)"
if [[ -z "${LIB}" ]]; then
  echo "错误: 未找到 resolve_python.sh" >&2
  exit 1
fi
# shellcheck source=lib/resolve_python.sh
source "${LIB}"

setup_portal_venv "${WEB_ROOT}"
echo "完成: ${WEB_ROOT}/.venv"
