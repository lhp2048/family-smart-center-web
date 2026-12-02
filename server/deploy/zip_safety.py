# server/deploy/zip_safety.py
from __future__ import annotations

import zipfile

from server.deploy.manifest import ManifestError


def is_safe_zip_member(name: str) -> bool:
    if not name:
        return True
    # Directory entries end with /; strip and apply the same path checks as files.
    check = name[:-1] if name.endswith("/") else name
    if not check:
        return True
    if "\\" in check:
        return False
    if check.startswith("/") or check.startswith("\\"):
        return False
    if len(check) >= 2 and check[1] == ":":
        return False
    parts = check.split("/")
    if any(part == ".." for part in parts):
        return False
    if any(part.startswith("/") for part in parts):
        return False
    return True


def validate_zip_members(archive: zipfile.ZipFile) -> None:
    for info in archive.infolist():
        name = info.filename
        if not is_safe_zip_member(name):
            raise ManifestError(f"压缩包含非法路径: {name}")
        # ZipInfo.external_attr high bits: symlink on Unix often 0o120000 << 16
        is_symlink = (info.external_attr >> 16) & 0o170000 == 0o120000
        if is_symlink:
            raise ManifestError(f"压缩包不允许符号链接: {name}")
