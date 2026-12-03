#!/usr/bin/env bash
# 安装家庭智能中心隧道 Skill 到 WorkBuddy
# 用法:
#   ./scripts/install-workbuddy-skill.sh
#   ./scripts/install-workbuddy-skill.sh http://127.0.0.1:18024

set -euo pipefail

SKILL_NAME="family-smart-center"
DEST="${HOME}/.workbuddy/skills/${SKILL_NAME}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
LOCAL_SRC="${PROJECT_ROOT}/skills/${SKILL_NAME}"

if [[ ! -f "${LOCAL_SRC}/SKILL.md" ]]; then
  echo "ERROR: 找不到 ${LOCAL_SRC}/SKILL.md" >&2
  exit 1
fi

mkdir -p "${DEST}"
cp "${LOCAL_SRC}/SKILL.md" "${DEST}/SKILL.md"

echo "已安装 WorkBuddy Skill: ${DEST}"
echo "请完全退出并重启 WorkBuddy。"
