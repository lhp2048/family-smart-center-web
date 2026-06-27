#!/usr/bin/env bash
# Service maintenance (single entry): install | start | stop | restart | status | uninstall
# Usage: ./service.sh install [--port 18024]
#        ./service.sh start
#        ./service.sh stop
#        ./service.sh restart [--force]
#        ./service.sh status
#        ./service.sh uninstall
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPTS="${ROOT}/scripts"

usage() {
  cat <<'EOF'
Usage: ./service.sh <action> [options]

Actions:
  install    Setup venv + autostart service
  start      Start service
  stop       Stop service
  restart    Restart service (--force)
  status     Show service status
  diagnose   Check bind address + LAN self-test
  uninstall  Remove autostart + stop

Examples:
  ./service.sh install
  ./service.sh install --port 18024
  ./service.sh restart --force
EOF
}

if [[ $# -lt 1 ]]; then
  usage >&2
  exit 1
fi

ACTION="$1"
shift

case "$(uname -s)" in
  Darwin) PLATFORM_SUFFIX=mac ;;
  Linux)  PLATFORM_SUFFIX=linux ;;
  MINGW* | MSYS* | CYGWIN*)
    echo "On Windows use: service.bat ${ACTION}" >&2
    exit 1
    ;;
  *)
    echo "Unsupported OS: $(uname -s)" >&2
    exit 1
    ;;
esac

case "${ACTION}" in
  install)
    exec bash "${SCRIPTS}/install_service_${PLATFORM_SUFFIX}.sh" "$@"
    ;;
  start)
    exec bash "${SCRIPTS}/start_service_${PLATFORM_SUFFIX}.sh" "$@"
    ;;
  stop)
    exec bash "${SCRIPTS}/stop_service_${PLATFORM_SUFFIX}.sh" "$@"
    ;;
  restart)
    exec bash "${SCRIPTS}/restart_service_${PLATFORM_SUFFIX}.sh" "$@"
    ;;
  status)
    exec bash "${SCRIPTS}/install_service_${PLATFORM_SUFFIX}.sh" --status "$@"
    ;;
  diagnose)
    if [[ -f "${SCRIPTS}/lib/service_common.sh" ]]; then
      # shellcheck source=lib/service_common.sh
      source "${SCRIPTS}/lib/service_common.sh"
    fi
    if [[ -f "${SCRIPTS}/lib/resolve_python.sh" ]]; then
      # shellcheck source=lib/resolve_python.sh
      source "${SCRIPTS}/lib/resolve_python.sh"
      show_portal_python_info "${ROOT}"
    fi
    if declare -F run_diagnose >/dev/null; then
      run_diagnose "${PORT:-18024}" "0.0.0.0"
      exit $?
    fi
    echo "service_common.sh not found" >&2
    exit 1
    ;;
  uninstall)
    exec bash "${SCRIPTS}/install_service_${PLATFORM_SUFFIX}.sh" --uninstall "$@"
    ;;
  -h | --help | help)
    usage
    exit 0
    ;;
  *)
    echo "Unknown action: ${ACTION}" >&2
    usage >&2
    exit 1
    ;;
esac
