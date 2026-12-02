#!/usr/bin/env python3
"""Create zip from dist/ using forward slashes (macOS/Linux friendly)."""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.deploy.zip_safety import is_safe_zip_member  # noqa: E402

SKIP_PARTS = {"__pycache__", ".pytest_cache"}
SKIP_NAMES = {".DS_Store"}
SKIP_SUFFIXES = {".pyc", ".pyo"}


def should_skip(path: Path) -> bool:
    if path.name in SKIP_NAMES:
        return True
    if any(part in SKIP_PARTS for part in path.parts):
        return True
    return path.suffix.lower() in SKIP_SUFFIXES


def pack_dist(dist_dir: Path, zip_path: Path) -> int:
    if not dist_dir.is_dir():
        print(f"ERROR: dist not found: {dist_dir}", file=sys.stderr)
        return 1

    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.is_file():
        zip_path.unlink()

    count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file_path in sorted(dist_dir.rglob("*")):
            if not file_path.is_file() or should_skip(file_path):
                continue
            arcname = file_path.relative_to(dist_dir).as_posix()
            if not is_safe_zip_member(arcname):
                print(f"ERROR: refusing unsafe zip member path: {arcname}", file=sys.stderr)
                return 1
            archive.write(file_path, arcname)
            count += 1

    print(f"Packed {count} files -> {zip_path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Pack dist directory into zip")
    parser.add_argument("dist", type=Path, help="dist directory")
    parser.add_argument("zip", type=Path, help="output zip path")
    args = parser.parse_args()
    return pack_dist(args.dist.resolve(), args.zip.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
