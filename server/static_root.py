from __future__ import annotations

import os
from pathlib import Path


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
