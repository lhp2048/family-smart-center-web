# tests/test_deploy_rollback.py
from __future__ import annotations

import json
import platform
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

from server.deploy.manifest import (
    ManifestError,
    find_manifest_in_zip,
    new_staging_id,
    save_staging,
)
from server.deploy.records import find_record, upsert_record
from server.deploy.service import (
    DeployError,
    _restore_install_dir,
    analyze_package,
    apply_package,
)


def _manifest(**overrides: object) -> dict:
    data: dict = {
        "id": "demo_svc",
        "title": "Demo",
        "version": "2.0.0",
        "validateFiles": ["product.json"],
        "platforms": {
            "darwin": {"serviceScript": "service.sh"},
            "linux": {"serviceScript": "service.sh"},
            "windows": {"serviceScript": "service.bat"},
        },
    }
    data.update(overrides)
    return data


def _write_package_zip(
    path: Path,
    manifest: dict,
    extra: dict[str, str] | None = None,
    *,
    include_service_sh: bool = True,
    include_service_bat: bool = True,
) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("product.json", json.dumps(manifest))
        if include_service_sh:
            zf.writestr("service.sh", "#!/bin/sh\nexit 0\n")
        if include_service_bat:
            zf.writestr("service.bat", "@echo off\r\n")
        zf.writestr("marker.txt", "from-zip")
        for name, content in (extra or {}).items():
            zf.writestr(name, content)


@pytest.fixture
def allow_any_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "server.deploy.service.ensure_allowed_path",
        lambda path, _message: Path(path).expanduser().resolve(),
    )


def test_upgrade_restores_marker_when_script_fails(
    tmp_path: Path, allow_any_path: None, mxonepeer_services_dir: Path
) -> None:
    root = tmp_path / "portal"
    install_dir = tmp_path / "install"
    install_dir.mkdir()
    (install_dir / "marker.txt").write_text("keep-me", encoding="utf-8")
    (install_dir / "product.json").write_text("{}", encoding="utf-8")

    upsert_record(
        root,
        _manifest(version="1.0.0"),
        install_dir=str(install_dir),
        port=None,
        zip_name="old.zip",
        action="install",
    )

    zip_path = tmp_path / "demo.zip"
    _write_package_zip(zip_path, _manifest(version="2.0.0"))
    staging_id = new_staging_id()
    save_staging(root, staging_id, zip_path, {"zipName": "demo.zip"})

    def _boom(_script, _args, _cwd, logs, job_writer=None):
        raise DeployError("boom", logs)

    with patch("server.deploy.service._run_script", side_effect=_boom):
        result = apply_package(
            root,
            staging_id=staging_id,
            install_dir=str(install_dir),
            action="upgrade",
        )

    assert result["ok"] is False
    assert (install_dir / "marker.txt").is_file()
    assert (install_dir / "marker.txt").read_text(encoding="utf-8") == "keep-me"
    assert any("已恢复原目录" in line for line in result.get("logs") or [])
    record = find_record(root, "demo_svc")
    assert record is not None
    assert record["version"] == "1.0.0"


def test_find_manifest_rejects_legacy_family_product_json_only(tmp_path: Path) -> None:
    zip_path = tmp_path / "legacy.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr(
            "family-product.json",
            json.dumps({"id": "demo_svc", "title": "Demo"}),
        )
    with pytest.raises(ManifestError, match="product.json"):
        find_manifest_in_zip(zip_path)


def test_find_manifest_in_zip_rejects_parent_path(tmp_path: Path) -> None:
    zip_path = tmp_path / "evil.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr(
            "product.json",
            json.dumps({"id": "demo_svc", "title": "Demo"}),
        )
        zf.writestr("../x", "evil")
    with pytest.raises(ManifestError, match="非法"):
        find_manifest_in_zip(zip_path)


def test_analyze_rejects_unsafe_zip(tmp_path: Path, allow_any_path: None) -> None:
    zip_path = tmp_path / "evil.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr(
            "product.json",
            json.dumps({"id": "demo_svc", "title": "Demo"}),
        )
        zf.writestr("../x", "evil")
    result = analyze_package(tmp_path / "portal", local_path=str(zip_path))
    assert result["ok"] is False
    assert "非法" in str(result.get("error") or "")


def test_apply_rejects_mismatched_action(
    tmp_path: Path, allow_any_path: None, mxonepeer_services_dir: Path
) -> None:
    root = tmp_path / "portal"
    install_dir = tmp_path / "install"
    install_dir.mkdir()
    (install_dir / "marker.txt").write_text("keep-me", encoding="utf-8")

    upsert_record(
        root,
        _manifest(version="1.0.0"),
        install_dir=str(install_dir),
        port=None,
        zip_name="old.zip",
        action="install",
    )

    zip_path = tmp_path / "demo.zip"
    _write_package_zip(zip_path, _manifest(version="2.0.0"))
    staging_id = new_staging_id()
    save_staging(root, staging_id, zip_path, {"zipName": "demo.zip"})

    result = apply_package(
        root,
        staging_id=staging_id,
        install_dir=str(install_dir),
        action="install",
    )

    assert result["ok"] is False
    assert (install_dir / "marker.txt").read_text(encoding="utf-8") == "keep-me"
    record = find_record(root, "demo_svc")
    assert record is not None
    assert record["version"] == "1.0.0"


def test_restore_keeps_backup_if_move_fails(tmp_path: Path) -> None:
    target = tmp_path / "install"
    target.mkdir()
    (target / "failed.txt").write_text("new-extract", encoding="utf-8")
    backup = tmp_path / ".install.bak-test"
    backup.mkdir()
    (backup / "marker.txt").write_text("keep-me", encoding="utf-8")

    with patch("server.deploy.service.shutil.move", side_effect=OSError("nope")):
        with pytest.raises(DeployError, match="恢复"):
            _restore_install_dir(target, backup)

    assert backup.is_dir()
    assert (backup / "marker.txt").read_text(encoding="utf-8") == "keep-me"
    assert target.is_dir()
    assert (target / "failed.txt").read_text(encoding="utf-8") == "new-extract"


@pytest.mark.skipif(
    platform.system().lower() == "windows",
    reason="unix-like missing service.sh",
)
def test_apply_rejects_zip_without_service_sh(
    tmp_path: Path, allow_any_path: None, mxonepeer_services_dir: Path
) -> None:
    root = tmp_path / "portal"
    install_dir = tmp_path / "fresh"
    zip_path = tmp_path / "demo.zip"
    _write_package_zip(
        zip_path,
        _manifest(version="1.0.0", defaultInstallDir=str(install_dir)),
        include_service_sh=False,
    )
    staging_id = new_staging_id()
    save_staging(root, staging_id, zip_path, {"zipName": "demo.zip"})

    result = apply_package(
        root,
        staging_id=staging_id,
        install_dir=str(install_dir),
        action="install",
    )

    assert result["ok"] is False
    assert "service.sh" in str(result.get("error") or "")
    assert find_record(root, "demo_svc") is None

    installed = tmp_path / "installed"
    installed.mkdir()
    (installed / "marker.txt").write_text("keep-me", encoding="utf-8")
    (installed / "product.json").write_text("{}", encoding="utf-8")
    upsert_record(
        root,
        _manifest(version="1.0.0"),
        install_dir=str(installed),
        port=None,
        zip_name="old.zip",
        action="install",
    )
    zip_path_up = tmp_path / "demo2.zip"
    _write_package_zip(
        zip_path_up,
        _manifest(version="2.0.0"),
        include_service_sh=False,
    )
    staging_up = new_staging_id()
    save_staging(root, staging_up, zip_path_up, {"zipName": "demo2.zip"})

    upgraded = apply_package(
        root,
        staging_id=staging_up,
        install_dir=str(installed),
        action="upgrade",
    )

    assert upgraded["ok"] is False
    assert "service.sh" in str(upgraded.get("error") or "")
    assert (installed / "marker.txt").read_text(encoding="utf-8") == "keep-me"
    record = find_record(root, "demo_svc")
    assert record is not None
    assert record["version"] == "1.0.0"
