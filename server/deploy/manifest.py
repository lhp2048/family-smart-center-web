from __future__ import annotations

import json
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import shutil

MANIFEST_FILENAME = "family-product.json"
REQUIRED_FIELDS = ("id", "title")


class ManifestError(Exception):
    pass


def _read_json(raw: str) -> dict[str, Any]:
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ManifestError("family-product.json 根节点必须是对象")
    return data


def normalize_manifest(data: dict[str, Any]) -> dict[str, Any]:
    missing = [field for field in REQUIRED_FIELDS if not data.get(field)]
    if missing:
        raise ManifestError(f"family-product.json 缺少字段: {', '.join(missing)}")

    version = int(data.get("manifestVersion") or 1)
    if version != 1:
        raise ManifestError(f"不支持的 manifestVersion: {version}")

    validate_files = data.get("validateFiles") or ["index.html"]
    if not isinstance(validate_files, list) or not validate_files:
        validate_files = ["index.html"]

    from server.deploy.skills import normalize_skills

    skills = normalize_skills(data)

    endpoints = data.get("endpoints")
    normalized_endpoints: dict[str, str] = {}
    if isinstance(endpoints, dict):
        for key, value in endpoints.items():
            if value is None:
                continue
            text = str(value).strip()
            if text:
                normalized_endpoints[str(key)] = text

    result = {
        "manifestVersion": 1,
        "id": str(data["id"]).strip(),
        "title": str(data["title"]).strip(),
        "subtitle": str(data.get("subtitle") or ""),
        "version": str(data.get("version") or ""),
        "port": int(data["port"]) if data.get("port") else None,
        "defaultInstallDir": str(data.get("defaultInstallDir") or f"~/{data['id']}"),
        "zipNameHint": str(data.get("zipNameHint") or f"{data['id']}.zip"),
        "packageType": str(data.get("packageType") or ""),
        "monorepoPath": str(data.get("monorepoPath") or ""),
        "validateFiles": [str(item) for item in validate_files],
        "healthPath": str(data.get("healthPath") or "/"),
        "endpoints": normalized_endpoints,
        "selfUpgrade": bool(data.get("selfUpgrade")),
        "platforms": data.get("platforms") if isinstance(data.get("platforms"), dict) else {},
        "build": data.get("build") if isinstance(data.get("build"), dict) else {},
    }
    if skills:
        result["skills"] = skills
    return result


def find_manifest_in_zip(zip_path: Path) -> tuple[dict[str, Any], str]:
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        candidates: list[tuple[int, str]] = []
        for name in names:
            if name.endswith("/"):
                continue
            base = Path(name).name
            if base != MANIFEST_FILENAME:
                continue
            depth = name.count("/")
            candidates.append((depth, name))

        if not candidates:
            raise ManifestError(
                f"压缩包内未找到 {MANIFEST_FILENAME}，请在 zip 根目录（或单层子目录）包含产品清单"
            )

        candidates.sort(key=lambda item: item[0])
        _, chosen = candidates[0]
        raw = archive.read(chosen).decode("utf-8")
        prefix = ""
        if "/" in chosen:
            prefix = chosen.rsplit("/", 1)[0] + "/"
        return normalize_manifest(_read_json(raw)), prefix


def suggest_action(
    manifest: dict[str, Any],
    record: dict[str, Any] | None,
    install_dir: Path,
) -> dict[str, Any]:
    validate_files = manifest["validateFiles"]
    dir_exists = install_dir.is_dir()
    files_ok = dir_exists and all((install_dir / name).is_file() for name in validate_files)

    if record and files_ok:
        action = "upgrade"
        old_ver = record.get("version") or "未知"
        new_ver = manifest.get("version") or "未知"
        message = (
            f"已安装「{record.get('title') or manifest['title']}」于 {install_dir}。"
            f" 将执行升级（{old_ver} → {new_ver}）。"
        )
    elif record and not files_ok:
        action = "install"
        message = (
            f"存在安装记录，但目录 {install_dir} 不完整，将按全新安装解压覆盖。"
        )
    elif files_ok:
        action = "upgrade"
        message = f"检测到目录 {install_dir} 已有该产品文件，将执行升级覆盖。"
    else:
        action = "install"
        message = f"未检测到已安装文件，将安装到 {install_dir}。"

    return {
        "action": action,
        "actionLabel": "升级" if action == "upgrade" else "安装",
        "message": message,
    }


def new_staging_id() -> str:
    return uuid.uuid4().hex


def staging_zip_path(root: Path, staging_id: str) -> Path:
    return root / "data" / "staging" / f"{staging_id}.zip"


def staging_meta_path(root: Path, staging_id: str) -> Path:
    return root / "data" / "staging" / f"{staging_id}.json"


def save_staging(root: Path, staging_id: str, zip_path: Path, meta: dict[str, Any]) -> None:
    staging_dir = root / "data" / "staging"
    staging_dir.mkdir(parents=True, exist_ok=True)
    target = staging_zip_path(root, staging_id)
    if zip_path.resolve() != target.resolve():
        if target.exists():
            target.unlink()
        shutil.copy2(zip_path, target)
    meta_path = staging_meta_path(root, staging_id)
    payload = {
        **meta,
        "stagingId": staging_id,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "zipPath": str(target),
    }
    meta_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_staging(root: Path, staging_id: str) -> dict[str, Any]:
    meta_path = staging_meta_path(root, staging_id)
    zip_path = staging_zip_path(root, staging_id)
    if not meta_path.is_file() or not zip_path.is_file():
        raise ManifestError("安装包暂存已失效，请重新选择 zip 并解析")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["zipPath"] = str(zip_path)
    return meta
