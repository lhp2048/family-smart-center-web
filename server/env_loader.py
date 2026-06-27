from __future__ import annotations

from pathlib import Path


def load_portal_env(root: Path, *, override: bool = False) -> bool:
    """Load ``<portal_root>/.env`` into ``os.environ`` (existing vars win by default)."""
    env_path = Path(root).expanduser().resolve() / ".env"
    if not env_path.is_file():
        return False
    try:
        from dotenv import load_dotenv
    except ImportError:
        return False
    load_dotenv(env_path, override=override)
    return True
