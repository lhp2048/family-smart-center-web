#!/usr/bin/env bash
# 安装家庭智能中心隧道 Skill 到 Cursor
# WorkBuddy 请使用: ./scripts/install-workbuddy-skill.sh
#
# 用法:
#   ./scripts/install-skill.sh --user

set -euo pipefail

SKILL_NAME="family-smart-center"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SOURCE_SKILL_DIR="${PROJECT_ROOT}/skills/${SKILL_NAME}"
SCOPE="project"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --user) SCOPE="user"; shift ;;
    --project) SCOPE="project"; shift ;;
    http://*|https://*) shift ;;
    *) shift ;;
  esac
done

if [[ ! -f "${SOURCE_SKILL_DIR}/SKILL.md" ]]; then
  echo "ERROR: 找不到 ${SOURCE_SKILL_DIR}/SKILL.md" >&2
  exit 1
fi

if [[ "${SCOPE}" == "user" ]]; then
  DEST="${HOME}/.cursor/skills/${SKILL_NAME}"
else
  DEST="${PROJECT_ROOT}/.cursor/skills/${SKILL_NAME}"
fi

mkdir -p "${DEST}"
cp "${SOURCE_SKILL_DIR}/SKILL.md" "${DEST}/SKILL.md"
echo "已安装 Cursor Skill: ${DEST}"
echo "请重启 Cursor。"
