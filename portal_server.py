#!/usr/bin/env python3
"""Launch Family Smart Center Web portal (FastAPI + static files)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def _local_ipv4_addresses() -> list[str]:
    import socket

    seen: set[str] = set()
    ordered: list[str] = []

    def add(ip: str) -> None:
        if ip.startswith("127.") or ip in seen:
            return
        seen.add(ip)
        ordered.append(ip)

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass

    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass

    return ordered


def _print_access_info(host: str, port: int) -> None:
    print(f"Portal server: http://{host}:{port}")
    if host in ("0.0.0.0", "::"):
        print("Listening on all interfaces (LAN enabled)")
        print(f"  Local: http://127.0.0.1:{port}/")
        for ip in _local_ipv4_addresses():
            print(f"  LAN:   http://{ip}:{port}/")
    elif host in ("127.0.0.1", "localhost"):
        print("WARNING: localhost only — LAN devices cannot connect")
        print("  Use HOST=0.0.0.0 or ./service.sh install --bind 0.0.0.0")
    else:
        print(f"  Access: http://{host}:{port}/")


def main() -> int:
    script_root = Path(__file__).resolve().parent
    if str(script_root) not in sys.path:
        sys.path.insert(0, str(script_root))

    from server.env_loader import load_portal_env

    # 尽早加载安装目录下的 .env，使 PORT / HOST / PORTAL_ADMIN_PASSWORD 等对 argparse 生效
    load_portal_env(script_root)

    parser = argparse.ArgumentParser(description="Family Smart Center Web portal server")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "18024")))
    parser.add_argument(
        "--root",
        default=".",
        help="Portal root directory (dist/ or project root)",
    )
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Enable auto-reload for local development",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"error: root directory not found: {root}", file=sys.stderr)
        return 1

    load_portal_env(root)
    os.environ["PORTAL_ROOT"] = str(root)
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    try:
        import uvicorn
    except ImportError:
        print("error: uvicorn not installed. Run: pip install -r requirements.txt", file=sys.stderr)
        return 1

    from server.static_root import resolve_static_root

    static_root = resolve_static_root(root)
    _print_access_info(args.host, args.port)
    print(f"Portal root: {root}")
    print(f"Static root: {static_root}")
    if static_root != root / "public" and (root / "public").is_dir():
        print("hint: dev mode uses public/; run start.bat from source tree or rebuild dist")
    reload_dirs = [str(root / "server")]
    if (root / "public").is_dir():
        reload_dirs.append(str(root / "public"))
    uvicorn.run(
        "server.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        reload_dirs=reload_dirs if args.reload else None,
        log_level="info",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
