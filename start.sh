#!/usr/bin/env bash
# 快捷入口 → scripts/dev.sh（本地开发请优先使用 scripts 下脚本）
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/scripts/dev.sh" "$@"
