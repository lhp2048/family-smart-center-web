# tests/test_zip_safety.py
from __future__ import annotations

import io
import zipfile

import pytest

from server.deploy.manifest import ManifestError
from server.deploy.zip_safety import is_safe_zip_member, validate_zip_members


def test_rejects_parent_segment() -> None:
    assert is_safe_zip_member("../evil") is False
    assert is_safe_zip_member("a/../../b") is False


def test_rejects_absolute_and_drive_and_backslash() -> None:
    assert is_safe_zip_member("/etc/passwd") is False
    assert is_safe_zip_member("C:/Windows/notepad.exe") is False
    assert is_safe_zip_member("foo\\bar") is False


def test_accepts_posix_relative() -> None:
    assert is_safe_zip_member("family-product.json") is True
    assert is_safe_zip_member("scripts/lib/x.sh") is True


def test_rejects_unsafe_directory_names() -> None:
    assert is_safe_zip_member("../evil/") is False
    assert is_safe_zip_member("/etc/") is False
    assert is_safe_zip_member("C:/x/") is False
    assert is_safe_zip_member("a\\b/") is False
    assert is_safe_zip_member("scripts/") is True
    assert is_safe_zip_member("") is True


def test_validate_zip_members_raises() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../x.txt", "x")
    buf.seek(0)
    with zipfile.ZipFile(buf) as zf:
        with pytest.raises(ManifestError, match="非法"):
            validate_zip_members(zf)


def test_validate_zip_members_rejects_symlink() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("link")
        info.external_attr = 0o120000 << 16
        zf.writestr(info, b"")
    buf.seek(0)
    with zipfile.ZipFile(buf) as zf:
        with pytest.raises(ManifestError, match="符号链接"):
            validate_zip_members(zf)
