from __future__ import annotations

import json
import os
import platform
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from server.deploy.fs_probe import is_dir_fast, is_file_fast
from server.deploy.manifest import MANIFEST_FILENAME, ManifestError, normalize_manifest
from server.deploy.skills import resolve_product_skills, skill_summary
from server.deploy.status import (
    check_ports_parallel,
    current_portal_port,
    inspect_install_dir,
)

# MXOnePeer / Family Smart 共用全局安装记录（不再使用 data/install-records.json）
_PRODUCT_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def global_services_dir() -> Path:
    override = (os.environ.get("MXONEPEER_SERVICES_DIR") or "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".mxonepeer" / "services"


def record_path(product_id: str) -> Path:
    return global_services_dir() / f"{product_id}.json"


def _validate_product_id(product_id: str) -> str:
    text = str(product_id or "").strip()
    if not text or not _PRODUCT_ID_RE.match(text):
        raise ValueError(
            f"product id 无效（仅允许字母、数字、下划线、连字符）: {product_id!r}"
        )
    return text


def _default_service_script() -> str:
    return "service.bat" if platform.system().lower() == "windows" else "service.sh"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_record_file(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    product_id = str(data.get("productId") or path.stem).strip()
    if not _PRODUCT_ID_RE.match(product_id):
        return None
    data["productId"] = product_id
    return data


def load_store(root: Path | None = None) -> dict[str, Any]:
    """Load all global service records. `root` kept for call-site compatibility."""
    del root
    directory = global_services_dir()
    directory.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for path in sorted(directory.glob("*.json")):
        item = _read_record_file(path)
        if item:
            records.append(item)
    records.sort(key=lambda item: item.get("title") or item.get("productId") or "")
    return {"records": records}


def find_record(root: Path | None, product_id: str) -> dict[str, Any] | None:
    del root
    try:
        product_id = _validate_product_id(product_id)
    except ValueError:
        return None
    return _read_record_file(record_path(product_id))


def upsert_record(
    root: Path | None,
    manifest: dict[str, Any],
    *,
    install_dir: str,
    port: int | None,
    zip_name: str = "",
    action: str = "install",
    service_script: str | None = None,
) -> dict[str, Any]:
    del root, action
    product_id = _validate_product_id(str(manifest["id"]))
    now = _utc_now()
    existing = _read_record_file(record_path(product_id))
    installed_at = now
    if existing and existing.get("installedAt"):
        installed_at = str(existing["installedAt"])

    resolved_dir = str(Path(install_dir).expanduser().resolve())
    port_value = port if port is not None else manifest.get("port")
    try:
        port_int = int(port_value) if port_value not in (None, "") else 0
    except (TypeError, ValueError):
        port_int = 0

    payload: dict[str, Any] = {
        "productId": product_id,
        "title": str(manifest.get("title") or product_id),
        "subtitle": str(manifest.get("subtitle") or ""),
        "version": str(manifest.get("version") or ""),
        "installDir": resolved_dir,
        "port": port_int,
        "healthPath": str(manifest.get("healthPath") or "/"),
        "serviceScript": service_script or _default_service_script(),
        "installedAt": installed_at,
        "updatedAt": now,
    }
    # 门户扩展字段（节点可忽略）
    if zip_name:
        payload["lastZipName"] = zip_name
    validate_files = manifest.get("validateFiles")
    if isinstance(validate_files, list) and validate_files:
        payload["validateFiles"] = [str(item) for item in validate_files]
    if manifest.get("skills"):
        payload["skills"] = manifest.get("skills")

    dest = record_path(product_id)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(dest)
    return payload


def remove_record(root: Path | None, product_id: str) -> bool:
    del root
    try:
        product_id = _validate_product_id(product_id)
    except ValueError:
        return False
    path = record_path(product_id)
    if not path.is_file():
        return False
    path.unlink(missing_ok=True)
    return True


def resolve_validate_files(record: dict[str, Any], install_dir: Path) -> list[str]:
    """优先读安装目录内 product.json。"""
    manifest_path = install_dir / MANIFEST_FILENAME
    if is_file_fast(manifest_path):
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = normalize_manifest(data)
            return manifest["validateFiles"]
        except (OSError, json.JSONDecodeError, ManifestError):
            pass

    stored = record.get("validateFiles")
    if isinstance(stored, list) and stored:
        return [str(item) for item in stored]

    return ["index.html"]


def read_manifest_extras(install_dir: Path) -> dict[str, Any]:
    manifest_path = install_dir / MANIFEST_FILENAME
    if not manifest_path.is_file():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest = normalize_manifest(data)
    except (OSError, json.JSONDecodeError, ManifestError):
        return {}
    return {
        "subtitle": manifest.get("subtitle") or "",
        "packageType": manifest.get("packageType") or "",
        "healthPath": manifest.get("healthPath") or "/",
        "statusPath": manifest.get("statusPath") or "",
    }


def list_installed(root: Path | None = None, *, probe_runtime: bool = True) -> list[dict[str, Any]]:
    self_port = current_portal_port()
    drafts: list[dict[str, Any]] = []
    health_checks: list[tuple[int, str]] = []
    check_keys: list[tuple[int, str] | None] = []

    for record in load_store(root)["records"]:
        install_dir = Path(str(record.get("installDir") or "")).expanduser()
        validate_files = resolve_validate_files(record, install_dir)
        extras = read_manifest_extras(install_dir)
        port = record.get("port")
        port_int = int(port) if port not in (None, "", 0) else None
        health_path = str(extras.get("healthPath") or record.get("healthPath") or "/")

        install_info = inspect_install_dir(install_dir, validate_files)
        running: bool | None
        check_key: tuple[int, str] | None = None

        if not probe_runtime:
            running = None
        elif port_int and self_port and port_int == self_port:
            running = True
        elif port_int:
            running = None
            check_key = (port_int, health_path)
            health_checks.append(check_key)
        else:
            running = False

        check_keys.append(check_key)
        drafts.append(
            {
                "record": record,
                "install_dir": install_dir,
                "extras": extras,
                "install_info": install_info,
                "running": running,
            }
        )

    health_results = check_ports_parallel(health_checks) if probe_runtime else {}

    items: list[dict[str, Any]] = []
    for draft, check_key in zip(drafts, check_keys):
        record = draft["record"]
        running = draft["running"]
        if running is None and check_key is not None:
            running = health_results.get(check_key, False)

        item = {
            **record,
            "installed": draft["install_info"]["installed"],
            "running": None if running is None else bool(running),
            "missingFiles": draft["install_info"].get("missingFiles", []),
            "installDirResolved": str(draft["install_dir"]),
        }
        extras = draft["extras"]
        if extras.get("subtitle") and not item.get("subtitle"):
            item["subtitle"] = extras["subtitle"]
        if extras.get("packageType"):
            item["packageType"] = extras["packageType"]
        if extras.get("statusPath"):
            item["statusPath"] = extras["statusPath"]

        skills = resolve_product_skills(record)
        summary = skill_summary(skills)
        if summary:
            item["skillSummary"] = summary
        items.append(item)

    return items
