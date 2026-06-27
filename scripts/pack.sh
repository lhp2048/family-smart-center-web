#!/usr/bin/env bash
# 将 dist 打成 zip，校验 manifest，写入 package-index
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEB_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
DIST="${WEB_ROOT}/dist"
OUT_DIR="${WEB_ROOT}/dist_out"

if [[ ! -f "${DIST}/index.html" ]]; then
  echo "错误: 请先执行 ./scripts/build.sh" >&2
  exit 1
fi

PYTHON="python3"
if [[ -x "${WEB_ROOT}/.venv/bin/python" ]]; then
  PYTHON="${WEB_ROOT}/.venv/bin/python"
fi

"${PYTHON}" "${SCRIPT_DIR}/bump_manifest_version.py" \
  --manifest "${WEB_ROOT}/family-product.json" \
  --dist "${DIST}"

"${PYTHON}" "${SCRIPT_DIR}/validate_manifest.py" "${WEB_ROOT}/family-product.json" --dist "${DIST}"

ZIP_NAME="$("${PYTHON}" -c "import json; print(json.load(open('${WEB_ROOT}/family-product.json', encoding='utf-8')).get('zipNameHint', 'family_smart_center_web.zip'))")"
ZIP_FILE="${OUT_DIR}/${ZIP_NAME}"
mkdir -p "${OUT_DIR}"
rm -f "${ZIP_FILE}"

(
  cd "${DIST}"
  zip -r "${ZIP_FILE}" . >/dev/null
)

"${PYTHON}" "${SCRIPT_DIR}/write_package_info.py" \
  --manifest "${WEB_ROOT}/family-product.json" \
  --zip "${ZIP_FILE}" \
  --dist "${DIST}"

echo ""
echo "Packed: ${ZIP_FILE}"
