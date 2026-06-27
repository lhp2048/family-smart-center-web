#!/usr/bin/env python3
"""Ensure portal .env exists from .env.example and sync install defaults (PORT / HOST)."""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

DEFAULT_ENV = """# 家庭智能中心 Web 门户 — 安装时自动生成，可直接编辑

PORT=18024
HOST=0.0.0.0

# 管理员密码：保存设置、安装升级、Skill 安装、重启服务
PORTAL_ADMIN_PASSWORD=admin
"""


def _set_env_value(text: str, key: str, value: str) -> str:
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=.*$", flags=re.MULTILINE)
    line = f"{key}={value}"
    if pattern.search(text):
        return pattern.sub(line, text, count=1)
    if text and not text.endswith("\n"):
        text += "\n"
    return f"{text}{line}\n"


def ensure_portal_env(
    root: Path,
    *,
    port: str | None = None,
    host: str | None = None,
) -> Path:
    root = root.expanduser().resolve()
    env_path = root / ".env"
    example_path = root / ".env.example"

    created = False
    if not env_path.is_file():
        if example_path.is_file():
            shutil.copy(example_path, env_path)
            created = True
        else:
            env_path.write_text(DEFAULT_ENV, encoding="utf-8")
            created = True

    text = env_path.read_text(encoding="utf-8")
    updated = False
    if port:
        text = _set_env_value(text, "PORT", str(port))
        updated = True
    if host:
        text = _set_env_value(text, "HOST", str(host))
        updated = True

    if updated or created:
        env_path.write_text(text, encoding="utf-8")

    if created:
        print(f"==> 已从模板创建 {env_path}")
    elif updated:
        parts = []
        if port:
            parts.append(f"PORT={port}")
        if host:
            parts.append(f"HOST={host}")
        print(f"==> 已更新 .env: {', '.join(parts)}")

    return env_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ensure portal .env from defaults")
    parser.add_argument("--root", default=".", help="Portal install directory")
    parser.add_argument("--port", default="", help="Sync PORT into .env")
    parser.add_argument("--host", default="", help="Sync HOST into .env")
    args = parser.parse_args(argv)

    ensure_portal_env(
        Path(args.root),
        port=args.port.strip() or None,
        host=args.host.strip() or None,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
