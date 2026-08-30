#!/usr/bin/env python3
"""打包前将 family-product.json 的 version 更新为 yy.Mdd.hhmm（见仓库 REQ.txt）。"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_VERSION_SPAN = re.compile(
    r'(<span\s+id="portalVersion"[^>]*>)(?:v)?[^<]*(</span>)',
    re.IGNORECASE,
)
_ASSET_REF = re.compile(
    r'(?P<pre>(?:href|src)=")(?P<path>/(?:css|js)/[^"?]+)(?:\?[^"]*)?(?P<post>")'
)


def format_portal_version(when: datetime | None = None) -> str:
    """格式: yy.Mdd.hhmm，例如 2026-06-27 15:47 -> 26.627.1547"""
    when = when or datetime.now()
    yy = when.year % 100
    mdd = f"{when.month}{when.day:02d}"
    hhmm = f"{when.hour:02d}{when.minute:02d}"
    return f"{yy}.{mdd}.{hhmm}"


def stamp_html_version(dist_path: Path, version: str) -> int:
    """Write packed version into footer spans and cache-bust css/js URLs."""
    if not dist_path.is_dir():
        return 0
    count = 0
    span_repl = rf"\1v{version}\2"
    asset_repl = rf"\g<pre>\g<path>?v={version}\g<post>"
    for html in sorted(dist_path.glob("*.html")):
        text = html.read_text(encoding="utf-8")
        new = _VERSION_SPAN.sub(span_repl, text)
        new = _ASSET_REF.sub(asset_repl, new)
        if new != text:
            html.write_text(new, encoding="utf-8")
            count += 1
    return count


def bump_manifest_version(
    manifest_path: Path,
    *,
    dist_path: Path | None = None,
    when: datetime | None = None,
) -> str:
    if not manifest_path.is_file():
        raise FileNotFoundError(f"未找到 {manifest_path}")

    version = format_portal_version(when)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["version"] = version
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    manifest_path.write_text(text, encoding="utf-8")

    if dist_path is not None:
        dist_manifest = dist_path / "family-product.json"
        if dist_manifest.is_file():
            dist_manifest.write_text(text, encoding="utf-8")
        stamp_html_version(dist_path, version)

    return version


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Bump family-product.json version at pack time")
    parser.add_argument(
        "--manifest",
        default=str(ROOT / "family-product.json"),
        help="Path to family-product.json",
    )
    parser.add_argument(
        "--dist",
        default=str(ROOT / "dist"),
        help="Sync dist/family-product.json if present",
    )
    args = parser.parse_args()

    manifest_path = Path(args.manifest).resolve()
    dist_path = Path(args.dist).resolve() if args.dist else None

    try:
        version = bump_manifest_version(manifest_path, dist_path=dist_path)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"version -> {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
