#!/usr/bin/env bash
# Resolve Python >= 3.10 for portal venv (prefer 3.13 > 3.12 > 3.11 > 3.10).
# Usage:
#   source scripts/lib/resolve_python.sh
#   resolve_python_bin              # sets RESOLVED_PYTHON
#   setup_portal_venv /path/to/app  # creates/updates .venv

PORTAL_MIN_PYTHON_MAJOR=3
PORTAL_MIN_PYTHON_MINOR=10

PORTAL_PYTHON_CANDIDATES=(
  python3.13
  python3.12
  python3.11
  python3.10
  /opt/homebrew/bin/python3.13
  /opt/homebrew/bin/python3.12
  /opt/homebrew/bin/python3.11
  /opt/homebrew/bin/python3.10
  /usr/local/bin/python3.13
  /usr/local/bin/python3.12
  /usr/local/bin/python3.11
  /usr/local/bin/python3.10
  /Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13
  /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12
  /Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11
  /Library/Frameworks/Python.framework/Versions/3.10/bin/python3.10
)

_python_meets_minimum() {
  local bin="$1"
  "${bin}" -c "import sys; raise SystemExit(0 if sys.version_info >= (${PORTAL_MIN_PYTHON_MAJOR}, ${PORTAL_MIN_PYTHON_MINOR}) else 1)" 2>/dev/null
}

_python_try_select() {
  local bin="$1"
  if [[ -x "${bin}" ]]; then
    :
  elif command -v "${bin}" >/dev/null 2>&1; then
    bin="$(command -v "${bin}")"
  else
    return 1
  fi
  if _python_meets_minimum "${bin}"; then
    RESOLVED_PYTHON="${bin}"
    RESOLVED_PYTHON_VERSION="$("${bin}" --version 2>&1 | head -n 1)"
    return 0
  fi
  return 1
}

_list_python_candidates() {
  local c seen=""
  for c in python3.13 python3.12 python3.11 python3.10 python3 python3.9 \
    /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12; do
    if [[ -x "${c}" ]] || command -v "${c}" >/dev/null 2>&1; then
      local bin="${c}"
      [[ -x "${bin}" ]] || bin="$(command -v "${bin}")"
      case " ${seen} " in
        *" ${bin} "*) continue ;;
      esac
      seen="${seen} ${bin}"
      echo "  ${bin}: $("${bin}" --version 2>&1 | head -n 1)"
    fi
  done
}

resolve_python_bin() {
  local requested="${1:-}"
  RESOLVED_PYTHON=""
  RESOLVED_PYTHON_VERSION=""

  if [[ -n "${requested}" ]]; then
    _python_try_select "${requested}" && return 0
    echo "ERROR: ${requested} not found or Python < ${PORTAL_MIN_PYTHON_MAJOR}.${PORTAL_MIN_PYTHON_MINOR}" >&2
    return 1
  fi

  if [[ -n "${PYTHON_BIN:-}" ]]; then
    _python_try_select "${PYTHON_BIN}" && return 0
    echo "ERROR: PYTHON_BIN=${PYTHON_BIN} is not usable (need >= 3.10)" >&2
    return 1
  fi

  local c
  for c in "${PORTAL_PYTHON_CANDIDATES[@]}"; do
    _python_try_select "${c}" && return 0
  done

  if command -v python3 >/dev/null 2>&1; then
    _python_try_select "$(command -v python3)" && return 0
  fi

  echo "ERROR: Python >= ${PORTAL_MIN_PYTHON_MAJOR}.${PORTAL_MIN_PYTHON_MINOR} required." >&2
  echo "Install python3.12 or run: PYTHON_BIN=python3.12 ./service.sh install" >&2
  echo "Detected:" >&2
  _list_python_candidates >&2
  return 1
}

_venv_needs_recreate() {
  local app_root="$1"
  local venv_py="${app_root}/.venv/bin/python"
  [[ ! -x "${venv_py}" ]] && return 0
  if ! "${venv_py}" -c "import sys; sys.exit(0 if sys.version_info >= (${PORTAL_MIN_PYTHON_MAJOR}, ${PORTAL_MIN_PYTHON_MINOR}) else 1)" 2>/dev/null; then
    return 0
  fi
  return 1
}

setup_portal_venv() {
  local app_root="$1"
  local requested="${2:-}"
  local venv="${app_root}/.venv"
  local venv_py="${venv}/bin/python"

  if ! resolve_python_bin "${requested}"; then
    return 1
  fi

  if _venv_needs_recreate "${app_root}"; then
    if [[ -d "${venv}" ]]; then
      echo "==> Removing old .venv (need Python >= ${PORTAL_MIN_PYTHON_MAJOR}.${PORTAL_MIN_PYTHON_MINOR})"
      rm -rf "${venv}"
    fi
  fi

  if [[ ! -x "${venv_py}" ]]; then
    echo "==> Creating venv"
    echo "    ${RESOLVED_PYTHON}"
    echo "    ${RESOLVED_PYTHON_VERSION}"
    "${RESOLVED_PYTHON}" -m venv "${venv}"
  else
    echo "==> Using existing venv"
    echo "    ${venv_py}"
    echo "    $("${venv_py}" --version 2>&1 | head -n 1)"
  fi

  "${venv_py}" -m pip install -U pip
  "${venv_py}" -m pip install -r "${app_root}/requirements.txt"

  echo "==> Verify imports"
  "${venv_py}" -c "import uvicorn; import fastapi" || {
    echo "ERROR: dependency install failed" >&2
    return 1
  }

  PORTAL_PYTHON="${venv_py}"
  export PORTAL_PYTHON

  local env_lib="${app_root}/scripts/lib/portal_env.sh"
  if [[ ! -f "${env_lib}" ]]; then
    env_lib="${app_root}/deploy/lib/portal_env.sh"
  fi
  if [[ -f "${env_lib}" ]]; then
    # shellcheck source=portal_env.sh
    source "${env_lib}"
    portal_ensure_env "${app_root}"
  elif [[ ! -f "${app_root}/.env" && -f "${app_root}/.env.example" ]]; then
    cp "${app_root}/.env.example" "${app_root}/.env"
    echo "==> Created .env from .env.example"
  fi

  return 0
}

show_portal_python_info() {
  local app_root="$1"
  local venv_py="${app_root}/.venv/bin/python"
  echo "Python candidates:"
  _list_python_candidates
  if [[ -x "${venv_py}" ]]; then
    echo "Active venv: ${venv_py}"
    echo "  $("${venv_py}" --version 2>&1 | head -n 1)"
  else
    echo "Active venv: (none)"
  fi
}
