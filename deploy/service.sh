#!/bin/sh
# MXOnePeer / portal: sh service.sh <action>
# Extra args after the action are ignored. Internal helpers may be bash.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
SCRIPTS="$ROOT/scripts"
ACTION=${1:-}

# Global install record helpers (MXOnePeer / Family Smart)
MXONEPEER_RECORD_READY=0
if [ -f "$SCRIPTS/lib/mxonepeer_record.sh" ]; then
  # shellcheck disable=SC1091
  . "$SCRIPTS/lib/mxonepeer_record.sh"
  MXONEPEER_RECORD_READY=1
elif [ -f "$ROOT/lib/mxonepeer_record.sh" ]; then
  # shellcheck disable=SC1091
  . "$ROOT/lib/mxonepeer_record.sh"
  MXONEPEER_RECORD_READY=1
fi

usage() {
  cat <<'EOF'
Usage: sh service.sh <action>

Actions:
  install    Setup venv + autostart service
  start      Start service
  stop       Stop service
  restart    Restart service
  status     Show service status
  diagnose   Check bind address + LAN self-test
  uninstall  Remove autostart + stop

Examples:
  sh service.sh install
  sh service.sh restart
EOF
}

case "$(uname -s)" in
  Darwin) PLATFORM_SUFFIX=mac ;;
  Linux) PLATFORM_SUFFIX=linux ;;
  MINGW*|MSYS*|CYGWIN*)
    echo "On Windows use: service.bat ${ACTION}" >&2
    exit 1
    ;;
  *)
    echo "Unsupported OS: $(uname -s)" >&2
    exit 1
    ;;
esac

run_helper() {
  _script=$1
  shift
  if [ ! -f "$_script" ]; then
    echo "Missing helper: $_script" >&2
    echo "Run from the install directory (zip root), or build dist first." >&2
    exit 1
  fi
  bash "$_script" "$@"
}

is_listening() {
  _port=${PORT:-18024}
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"$_port" -sTCP:LISTEN >/dev/null 2>&1
    return $?
  fi
  if command -v ss >/dev/null 2>&1; then
    ss -ltn 2>/dev/null | grep -q ":${_port}"
    return $?
  fi
  return 1
}

case "$ACTION" in
  install)
    run_helper "$SCRIPTS/install_service_${PLATFORM_SUFFIX}.sh"
    if [ "$MXONEPEER_RECORD_READY" = "1" ]; then
      mxonepeer_write_record
    fi
    echo "installed"
    ;;
  start)
    run_helper "$SCRIPTS/start_service_${PLATFORM_SUFFIX}.sh"
    echo "started"
    ;;
  stop)
    run_helper "$SCRIPTS/stop_service_${PLATFORM_SUFFIX}.sh"
    echo "stopped"
    ;;
  restart)
    # Child helpers no-op when already listening unless --force is set.
    # Portal/MXOnePeer pass action only; translate internally.
    run_helper "$SCRIPTS/restart_service_${PLATFORM_SUFFIX}.sh" --force
    echo "started"
    ;;
  status)
    run_helper "$SCRIPTS/install_service_${PLATFORM_SUFFIX}.sh" --status
    if is_listening; then
      echo "running"
    else
      echo "stopped"
    fi
    ;;
  diagnose)
    if [ ! -f "$SCRIPTS/lib/service_common.sh" ]; then
      echo "service_common.sh not found" >&2
      exit 1
    fi
    bash -c '
      set -euo pipefail
      ROOT="$1"
      SCRIPTS="$2"
      # shellcheck disable=SC1091
      . "$SCRIPTS/lib/service_common.sh"
      if [ -f "$SCRIPTS/lib/resolve_python.sh" ]; then
        . "$SCRIPTS/lib/resolve_python.sh"
        show_portal_python_info "$ROOT"
      fi
      if declare -F run_diagnose >/dev/null; then
        run_diagnose "${PORT:-18024}" "0.0.0.0"
        exit $?
      fi
      echo "service_common.sh not found" >&2
      exit 1
    ' _ "$ROOT" "$SCRIPTS"
    ;;
  uninstall)
    run_helper "$SCRIPTS/install_service_${PLATFORM_SUFFIX}.sh" --uninstall
    if [ "$MXONEPEER_RECORD_READY" = "1" ]; then
      mxonepeer_remove_record
    fi
    echo "uninstalled"
    ;;
  -h|--help|help)
    usage
    exit 0
    ;;
  *)
    if [ -n "$ACTION" ]; then
      echo "Unknown action: ${ACTION}" >&2
    fi
    usage >&2
    exit 1
    ;;
esac
