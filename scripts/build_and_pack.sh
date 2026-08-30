#!/usr/bin/env bash
# Build dist + pack zip (pack.sh now builds first)
# Usage: ./scripts/build_and_pack.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

"${SCRIPT_DIR}/pack.sh"

echo ""
echo "Packed zip supports Windows / Linux / macOS deploy."
echo "See dist/INSTALL.txt after unzip."
