from __future__ import annotations

import os

DEFAULT_ADMIN_PASSWORD = "admin"


def admin_password() -> str:
    raw = os.environ.get("PORTAL_ADMIN_PASSWORD")
    if raw is None or str(raw).strip() == "":
        return DEFAULT_ADMIN_PASSWORD
    return str(raw).strip()


def verify_admin_password(provided: str | None) -> bool:
    if provided is None:
        return False
    return provided == admin_password()
