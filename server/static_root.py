from __future__ import annotations

import os
import shutil
from pathlib import Path

STATIC_NO_CACHE = "no-cache, no-store, must-revalidate"
_STATIC_HTML = (
    "index.html",
    "portal.html",
    "marketing.html",
    "deploy.html",
    "settings.html",
)
_STATIC_DIRS = ("css", "js")


def should_disable_cache(path: str) -> bool:
    """HTML/JS/CSS must not be cached so zip self-upgrade is visible after refresh."""
    if not path or path == "/":
        return True
    lowered = path.lower()
    return lowered.endswith((".html", ".css", ".js"))


def sync_extracted_static_into_public(root: Path) -> bool:
    """Copy zip-root static files into public/ when both layouts exist.

    A process started from a source tree mounts StaticFiles on public/.
    Portal zip extracts HTML/JS/CSS to the repo root, so the running page
    would stay old while family-product.json (API version) already updated.
    """
    root = root.resolve()
    public = root / "public"
    if not (public.is_dir() and (public / "index.html").is_file()):
        return False
    copied = False
    for name in _STATIC_HTML:
        src = root / name
        if src.is_file():
            shutil.copy2(src, public / name)
            copied = True
    for folder in _STATIC_DIRS:
        src_dir = root / folder
        if not src_dir.is_dir():
            continue
        dest_dir = public / folder
        dest_dir.mkdir(parents=True, exist_ok=True)
        for item in src_dir.rglob("*"):
            if not item.is_file():
                continue
            dest = dest_dir / item.relative_to(src_dir)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest)
            copied = True
    return copied


def resolve_static_root(root: Path) -> Path:
    """Resolve directory served as static site root."""
    root = root.resolve()
    override = os.environ.get("PORTAL_STATIC_ROOT", "").strip()
    if override:
        path = Path(override).expanduser().resolve()
        if path.is_dir():
            return path

    public = root / "public"
    has_public = public.is_dir() and (public / "index.html").is_file()
    has_root_html = (root / "index.html").is_file()

    if os.environ.get("PORTAL_DEV", "") == "1" and has_public:
        return public

    if has_root_html:
        return root

    if has_public:
        return public

    return root
