from __future__ import annotations

import platform
from pathlib import Path


def is_path_allowed(path: Path) -> bool:
    resolved = path.resolve()
    home = Path.home().resolve()
    try:
        resolved.relative_to(home)
        return True
    except ValueError:
        pass

    if platform.system() == "Windows":
        parts = resolved.parts
        home_parts = home.parts
        if len(parts) >= 3 and parts[1].lower() == "users":
            if len(home_parts) >= 3 and parts[2].lower() == home_parts[2].lower():
                return True
    return False


def ensure_allowed_path(path: Path, message: str) -> Path:
    if not is_path_allowed(path):
        raise ValueError(message)
    return path.resolve()
