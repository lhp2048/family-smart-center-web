#!/usr/bin/env python3
"""Dev launcher with reliable Ctrl+C / process-tree cleanup (especially on Windows)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path


def _web_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _python_exe(web_root: Path) -> Path:
    venv_py = web_root / ".venv" / "Scripts" / "python.exe"
    if venv_py.is_file():
        return venv_py
    venv_py = web_root / ".venv" / "bin" / "python"
    if venv_py.is_file():
        return venv_py
    return Path(sys.executable)


def _kill_port_listeners(port: int) -> None:
    if sys.platform == "win32":
        result = subprocess.run(
            ["netstat", "-ano"],
            capture_output=True,
            text=True,
            check=False,
        )
        for line in result.stdout.splitlines():
            if f":{port}" not in line or "LISTENING" not in line.upper():
                continue
            parts = line.split()
            if not parts:
                continue
            pid = parts[-1]
            if pid.isdigit() and pid not in {"0", str(os.getpid())}:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", pid],
                    capture_output=True,
                    check=False,
                )
        return

    try:
        out = subprocess.check_output(["lsof", "-ti", f"tcp:{port}"], text=True, stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return
    for pid in out.split():
        if pid.isdigit():
            subprocess.run(["kill", "-9", pid], capture_output=True, check=False)


def _stop_process(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True,
            check=False,
        )
        return
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()


def main() -> int:
    web_root = _web_root()
    py = _python_exe(web_root)

    env_script = web_root / "scripts" / "ensure_portal_env.py"
    if env_script.is_file():
        subprocess.run(
            [str(py), str(env_script), "--root", str(web_root)],
            cwd=str(web_root),
            check=False,
        )

    host = os.environ.get("HOST", "127.0.0.1")
    port = os.environ.get("PORT", "18024")
    env_file = web_root / ".env"
    if env_file.is_file():
        try:
            from dotenv import dotenv_values

            values = dotenv_values(env_file)
            if values.get("HOST"):
                host = str(values["HOST"])
            if values.get("PORT"):
                port = str(values["PORT"])
        except ImportError:
            pass

    env = os.environ.copy()
    env["PORTAL_ROOT"] = str(web_root)
    env["PORTAL_DEV"] = "1"
    env["PYTHONUNBUFFERED"] = "1"

    cmd = [
        str(py),
        str(web_root / "portal_server.py"),
        "--host",
        host,
        "--port",
        port,
        "--root",
        str(web_root),
        "--reload",
    ]

    proc = subprocess.Popen(cmd, cwd=str(web_root), env=env)
    port_int = int(port)

    def shutdown(signum: int | None = None, frame=None) -> None:  # noqa: ARG001
        _stop_process(proc)
        _kill_port_listeners(port_int)
        raise SystemExit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, shutdown)

    try:
        return proc.wait()
    except KeyboardInterrupt:
        shutdown()
        return 0
    finally:
        _stop_process(proc)
        _kill_port_listeners(port_int)


if __name__ == "__main__":
    raise SystemExit(main())
