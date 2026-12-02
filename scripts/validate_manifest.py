#!/usr/bin/env python3
"""校验 family-product.json，打包前调用。"""

from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.deploy.manifest import ManifestError, normalize_manifest  # noqa: E402


def validate_file(manifest_path: Path, *, check_dist: Path | None = None) -> dict:
    if not manifest_path.is_file():
        raise ManifestError(f"未找到 {manifest_path}")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest = normalize_manifest(data)
    if check_dist and check_dist.is_dir():
        missing = [
            name for name in manifest["validateFiles"] if not (check_dist / name).is_file()
        ]
        if missing:
            raise ManifestError(
                f"dist 缺少 validateFiles 声明的文件: {', '.join(missing)}"
            )
        system = platform.system().lower()
        key = (
            "darwin"
            if system == "darwin"
            else "windows"
            if system == "windows"
            else "linux"
        )
        cfg = (manifest.get("platforms") or {}).get(key) or {}
        script = cfg.get("serviceScript") or (
            "service.bat" if key == "windows" else "service.sh"
        )
        if not (check_dist / script).is_file():
            raise ManifestError(f"dist 缺少当前系统维护脚本: {script}")
    return manifest


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Validate family-product.json")
    parser.add_argument(
        "manifest",
        nargs="?",
        default=str(ROOT / "family-product.json"),
        help="Path to family-product.json",
    )
    parser.add_argument(
        "--dist",
        default="",
        help="Optional dist directory to verify validateFiles exist",
    )
    args = parser.parse_args()

    manifest_path = Path(args.manifest).resolve()
    dist = Path(args.dist).resolve() if args.dist else None
    try:
        manifest = validate_file(manifest_path, check_dist=dist)
    except (ManifestError, json.JSONDecodeError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"OK: family-product.json")
    print(f"  id:      {manifest['id']}")
    print(f"  title:   {manifest['title']}")
    print(f"  version: {manifest.get('version') or '(未填)'}")
    print(f"  port:    {manifest.get('port') or '(无)'}")
    if manifest.get("zipNameHint"):
        print(f"  zip:     {manifest['zipNameHint']}")
    skills = manifest.get("skills")
    if isinstance(skills, dict) and skills.get("items"):
        print(f"  skills:  {len(skills['items'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
