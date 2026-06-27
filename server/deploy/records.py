from __future__ import annotations

import json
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


def records_path(root: Path) -> Path:
    return root / "data" / "install-records.json"


def load_store(root: Path) -> dict[str, Any]:
    path = records_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        return {"records": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("records"), list):
        return {"records": []}
    return data


def save_store(root: Path, store: dict[str, Any]) -> None:
    path = records_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def find_record(root: Path, product_id: str) -> dict[str, Any] | None:
    for item in load_store(root)["records"]:
        if item.get("productId") == product_id:
            return item
    return None


def upsert_record(
    root: Path,
    manifest: dict[str, Any],
    *,
    install_dir: str,
    port: int | None,
    zip_name: str,
    action: str,
) -> dict[str, Any]:
    store = load_store(root)
    records: list[dict[str, Any]] = store["records"]
    now = datetime.now(timezone.utc).isoformat()
    product_id = manifest["id"]
    existing = next((item for item in records if item.get("productId") == product_id), None)

    payload = {
        "productId": product_id,
        "title": manifest["title"],
        "subtitle": manifest.get("subtitle") or "",
        "version": manifest.get("version") or "",
        "installDir": install_dir,
        "port": port or manifest.get("port"),
        "healthPath": manifest.get("healthPath") or "/",
        "validateFiles": list(manifest.get("validateFiles") or ["index.html"]),
        "skills": manifest.get("skills"),
        "lastZipName": zip_name,
        "updatedAt": now,
    }

    if existing:
        payload["installedAt"] = existing.get("installedAt") or now
        if action == "install" and not existing.get("installedAt"):
            payload["installedAt"] = now
        records = [item for item in records if item.get("productId") != product_id]
    else:
        payload["installedAt"] = now

    records.append(payload)
    store["records"] = sorted(records, key=lambda item: item.get("title") or item.get("productId"))
    save_store(root, store)
    return payload


def remove_record(root: Path, product_id: str) -> bool:
    store = load_store(root)
    before = len(store["records"])
    store["records"] = [item for item in store["records"] if item.get("productId") != product_id]
    if len(store["records"]) == before:
        return False
    save_store(root, store)
    return True


def resolve_validate_files(record: dict[str, Any], install_dir: Path) -> list[str]:
    """优先读安装目录内 family-product.json，避免旧 install-records 里错误的 index.html 校验。"""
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


def list_installed(root: Path, *, probe_runtime: bool = True) -> list[dict[str, Any]]:
    self_port = current_portal_port()
    drafts: list[dict[str, Any]] = []
    health_checks: list[tuple[int, str]] = []
    check_keys: list[tuple[int, str] | None] = []

    for record in load_store(root)["records"]:
        install_dir = Path(str(record.get("installDir") or "")).expanduser()
        validate_files = resolve_validate_files(record, install_dir)
        extras = read_manifest_extras(install_dir)
        port = record.get("port")
        port_int = int(port) if port is not None else None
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
