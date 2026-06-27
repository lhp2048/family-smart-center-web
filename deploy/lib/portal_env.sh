#!/usr/bin/env bash
# Portal .env helpers (sourced by install/run scripts)

portal_load_dotenv() {
  local app_root="$1"
  local env_file="${app_root}/.env"
  if [[ -f "${env_file}" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "${env_file}"
    set +a
  fi
}

portal_ensure_env() {
  local app_root="$1"
  local port="${2:-}"
  local host="${3:-}"
  local py=""
  local script="${app_root}/scripts/ensure_portal_env.py"

  if [[ -x "${app_root}/.venv/bin/python" ]]; then
    py="${app_root}/.venv/bin/python"
  elif [[ -x "${app_root}/.venv/Scripts/python.exe" ]]; then
    py="${app_root}/.venv/Scripts/python.exe"
  elif command -v python3 >/dev/null 2>&1; then
    py="$(command -v python3)"
  fi

  if [[ -n "${py}" && -f "${script}" ]]; then
    local args=(--root "${app_root}")
    [[ -n "${port}" ]] && args+=(--port "${port}")
    [[ -n "${host}" ]] && args+=(--host "${host}")
    "${py}" "${script}" "${args[@]}"
    return 0
  fi

  if [[ ! -f "${app_root}/.env" && -f "${app_root}/.env.example" ]]; then
    cp "${app_root}/.env.example" "${app_root}/.env"
    echo "==> 已从 .env.example 创建 .env"
  fi
}
