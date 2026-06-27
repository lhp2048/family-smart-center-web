from __future__ import annotations

import os
import platform
import socket
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from server.deploy.fs_probe import is_dir_fast, is_file_fast

HEALTH_TIMEOUT_SEC = 0.8


def expand_user_path(raw: str) -> Path:
    return Path(raw).expanduser().resolve()


def current_portal_port() -> int | None:
    raw = os.environ.get("PORT", "18024")
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def check_port_open(port: int, timeout: float = HEALTH_TIMEOUT_SEC) -> bool:
    if not port:
        return False
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def check_port_health(port: int, health_path: str = "/", timeout: float = HEALTH_TIMEOUT_SEC) -> bool:
    if not port:
        return False
    self_port = current_portal_port()
    if self_port and int(port) == self_port:
        return True
    path = health_path if health_path.startswith("/") else f"/{health_path}"
    url = f"http://127.0.0.1:{port}{path}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return 200 <= response.status < 500
    except (urllib.error.URLError, TimeoutError, OSError):
        return check_port_open(port, timeout=timeout)


def check_ports_parallel(checks: list[tuple[int, str]]) -> dict[tuple[int, str], bool]:
    if not checks:
        return {}
    unique = list(dict.fromkeys(checks))
    results: dict[tuple[int, str], bool] = {}
    workers = min(len(unique), 8)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_map = {
            pool.submit(check_port_health, port, path): (port, path)
            for port, path in unique
        }
        for future in as_completed(future_map):
            key = future_map[future]
            try:
                results[key] = bool(future.result())
            except Exception:
                results[key] = False
    return results


def inspect_install_dir(install_dir: Path, validate_files: list[str]) -> dict[str, Any]:
    if not is_dir_fast(install_dir):
        return {"installed": False, "missingFiles": list(validate_files)}
    missing = [
        name for name in validate_files if not is_file_fast(install_dir / name)
    ]
    return {
        "installed": len(missing) == 0,
        "missingFiles": missing,
        "path": str(install_dir),
    }


def build_runtime_status(
    manifest: dict[str, Any],
    install_dir: Path,
    *,
    running: bool | None = None,
) -> dict[str, Any]:
    validate_files = list(manifest.get("validateFiles") or ["index.html"])
    install_info = inspect_install_dir(install_dir, validate_files)
    port = manifest.get("port")
    if port is not None:
        port = int(port)
    if running is None:
        health_path = str(manifest.get("healthPath") or "/")
        self_port = current_portal_port()
        if port and self_port and port == self_port:
            running = True
        else:
            running = bool(port and check_port_open(port))
    return {
        "installed": install_info["installed"],
        "running": running,
        "missingFiles": install_info.get("missingFiles", []),
        "installDirResolved": str(install_dir),
        "platform": platform.system(),
    }
