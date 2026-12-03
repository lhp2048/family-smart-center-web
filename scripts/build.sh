#!/usr/bin/env bash
# 组装 family_smart_center_web dist（门户静态页 + Python 服务）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEB_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
DIST="${WEB_ROOT}/dist"

PYTHON="python3"
if [[ -x "${WEB_ROOT}/.venv/bin/python" ]]; then
  PYTHON="${WEB_ROOT}/.venv/bin/python"
fi

echo "==> 组装 dist"
rm -rf "${DIST}"
mkdir -p "${DIST}/scripts" "${DIST}/data"

cp -R "${WEB_ROOT}/public/." "${DIST}/"
cp -R "${WEB_ROOT}/server" "${DIST}/server"
find "${DIST}/server" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
cp "${WEB_ROOT}/portal_server.py" "${DIST}/portal_server.py"
cp "${WEB_ROOT}/requirements.txt" "${DIST}/requirements.txt"
cp "${WEB_ROOT}/product.json" "${DIST}/product.json"
cp "${WEB_ROOT}/site-config.example.json" "${DIST}/site-config.example.json"
cp "${WEB_ROOT}/.env.example" "${DIST}/.env.example"
cp "${WEB_ROOT}/scripts/ensure_portal_env.py" "${DIST}/scripts/ensure_portal_env.py"
cp "${WEB_ROOT}/scripts/install-workbuddy-skill.sh" "${DIST}/scripts/install-workbuddy-skill.sh"
cp "${WEB_ROOT}/scripts/install-skill.sh" "${DIST}/scripts/install-skill.sh"
cp "${WEB_ROOT}/scripts/install-workbuddy-skill.bat" "${DIST}/scripts/install-workbuddy-skill.bat"
cp "${WEB_ROOT}/scripts/install-skill.bat" "${DIST}/scripts/install-skill.bat"
mkdir -p "${DIST}/skills"
cp -R "${WEB_ROOT}/skills/family-smart-center" "${DIST}/skills/family-smart-center"
if [[ -f "${WEB_ROOT}/site-config.json" ]]; then
  cp "${WEB_ROOT}/site-config.json" "${DIST}/site-config.json"
else
  cp "${WEB_ROOT}/site-config.example.json" "${DIST}/site-config.json"
fi

cp "${WEB_ROOT}/deploy/INSTALL.txt" "${DIST}/INSTALL.txt"
for name in service install; do
  [[ -f "${WEB_ROOT}/deploy/${name}.bat" ]] && cp "${WEB_ROOT}/deploy/${name}.bat" "${DIST}/${name}.bat"
  [[ -f "${WEB_ROOT}/deploy/${name}.sh" ]] && cp "${WEB_ROOT}/deploy/${name}.sh" "${DIST}/${name}.sh"
done
cp "${WEB_ROOT}/deploy/windows/"*.bat "${DIST}/scripts/" 2>/dev/null || true
cp "${WEB_ROOT}/deploy/linux/"*.sh "${DIST}/scripts/"
cp "${WEB_ROOT}/deploy/mac/"*.sh "${DIST}/scripts/"
mkdir -p "${DIST}/scripts/lib"
cp "${WEB_ROOT}/deploy/lib/"*.sh "${DIST}/scripts/lib/" 2>/dev/null || true
chmod +x "${DIST}/scripts/"*.sh "${DIST}/portal_server.py" 2>/dev/null || true
chmod +x "${DIST}/"*.sh 2>/dev/null || true

"${PYTHON}" "${SCRIPT_DIR}/normalize_shell.py" "${WEB_ROOT}/deploy" "${SCRIPT_DIR}" "${DIST}"

"${PYTHON}" "${SCRIPT_DIR}/validate_manifest.py" "${WEB_ROOT}/product.json" --dist "${DIST}"

echo ""
echo "构建完成: ${DIST}"
echo "打 zip: ${WEB_ROOT}/scripts/pack.sh"
echo "部署: 见 dist/INSTALL.txt (Windows / Linux / macOS)"
