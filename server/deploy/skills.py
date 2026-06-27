from __future__ import annotations

import json
import platform
import subprocess
from pathlib import Path
from typing import Any

from server.deploy.fs_probe import is_dir_fast
from server.deploy.manifest import MANIFEST_FILENAME, ManifestError, normalize_manifest

SKILL_TARGETS: dict[str, str] = {
    "workbuddy": "WorkBuddy",
    "cursor": "Cursor",
}


class SkillInstallError(Exception):
    def __init__(self, message: str, logs: list[str] | None = None) -> None:
        super().__init__(message)
        self.logs = logs or []


def normalize_skills(data: dict[str, Any]) -> dict[str, Any] | None:
    raw = data.get("skills")
    if not isinstance(raw, dict):
        return None

    items_raw = raw.get("items")
    if not isinstance(items_raw, list):
        items_raw = []

    items: list[dict[str, str]] = []
    for entry in items_raw:
        if not isinstance(entry, dict):
            continue
        skill_id = str(entry.get("id") or "").strip()
        if not skill_id:
            continue
        items.append(
            {
                "id": skill_id,
                "title": str(entry.get("title") or skill_id).strip(),
                "description": str(entry.get("description") or "").strip(),
                "version": str(entry.get("version") or "").strip(),
                "path": str(entry.get("path") or "").strip(),
            }
        )

    install_scripts: dict[str, dict[str, Any]] = {}
    scripts_raw = raw.get("installScripts")
    if isinstance(scripts_raw, dict):
        for target, cfg in scripts_raw.items():
            target_key = str(target).strip().lower()
            if not target_key:
                continue
            if isinstance(cfg, str):
                script = cfg.strip()
                install_scripts[target_key] = {
                    "unix": script,
                    "windows": script.replace(".sh", ".bat") if script.endswith(".sh") else script,
                    "args": [],
                }
                continue
            if not isinstance(cfg, dict):
                continue
            unix = str(cfg.get("unix") or cfg.get("script") or "").strip()
            windows = str(cfg.get("windows") or "").strip()
            if not windows and unix.endswith(".sh"):
                windows = unix.replace(".sh", ".bat")
            args = cfg.get("args") or []
            if not isinstance(args, list):
                args = []
            install_scripts[target_key] = {
                "unix": unix,
                "windows": windows,
                "args": [str(item) for item in args],
            }

    if not items and not install_scripts:
        return None

    return {
        "installScripts": install_scripts,
        "items": items,
        "hasSkills": len(items) > 0,
    }


def load_skills_from_install_dir(install_dir: Path) -> dict[str, Any] | None:
    manifest_path = install_dir / MANIFEST_FILENAME
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest = normalize_manifest(data)
    except (OSError, json.JSONDecodeError, ManifestError):
        return None
    skills = manifest.get("skills")
    return skills if isinstance(skills, dict) else None


def resolve_product_skills(record: dict[str, Any]) -> dict[str, Any] | None:
    install_dir = Path(str(record.get("installDir") or "")).expanduser()
    from_disk: dict[str, Any] | None = None
    if is_dir_fast(install_dir):
        from_disk = load_skills_from_install_dir(install_dir)

    stored = record.get("skills")
    if from_disk and from_disk.get("hasSkills"):
        return from_disk
    if isinstance(stored, dict) and stored.get("hasSkills"):
        return stored
    if from_disk:
        return from_disk
    return stored if isinstance(stored, dict) else None


def skill_summary(skills: dict[str, Any] | None) -> dict[str, Any] | None:
    if not skills or not skills.get("hasSkills"):
        return None
    items = skills.get("items") or []
    return {
        "count": len(items),
        "items": [
            {
                "id": item.get("id"),
                "title": item.get("title") or item.get("id"),
                "version": item.get("version") or "",
            }
            for item in items
        ],
        "targets": list_skill_targets(skills),
    }


def list_skill_targets(skills: dict[str, Any]) -> list[dict[str, str]]:
    scripts = skills.get("installScripts") or {}
    targets: list[dict[str, str]] = []
    for key, label in SKILL_TARGETS.items():
        cfg = scripts.get(key)
        if isinstance(cfg, dict) and (cfg.get("unix") or cfg.get("windows")):
            targets.append({"id": key, "label": label})
    return targets


def _pick_skill_item(skills: dict[str, Any], skill_id: str | None) -> dict[str, str]:
    items = skills.get("items") or []
    if not items:
        raise SkillInstallError("该产品未声明 Skill")
    if skill_id:
        for item in items:
            if item.get("id") == skill_id:
                return item
        raise SkillInstallError(f"未找到 Skill: {skill_id}")
    if len(items) == 1:
        return items[0]
    raise SkillInstallError("存在多个 Skill，请指定 skillId")


def _resolve_script(skills: dict[str, Any], target: str) -> tuple[Path, list[str]]:
    target_key = target.strip().lower()
    scripts = skills.get("installScripts") or {}
    cfg = scripts.get(target_key)
    if not isinstance(cfg, dict):
        raise SkillInstallError(f"该产品不支持安装到 {SKILL_TARGETS.get(target_key, target)}")

    is_windows = platform.system() == "Windows"
    rel = str(cfg.get("windows") if is_windows else cfg.get("unix") or "").strip()
    if not rel:
        raise SkillInstallError(f"缺少 {target_key} 安装脚本配置")

    args = [str(item) for item in (cfg.get("args") or [])]
    return Path(rel), args


def _normalize_script_text(script: Path) -> None:
    if script.suffix.lower() != ".sh" or not script.is_file():
        return
    raw = script.read_bytes()
    if b"\r" not in raw:
        return
    script.write_bytes(raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n"))


def _run_install_script(script: Path, args: list[str], cwd: Path) -> list[str]:
    if not script.is_file():
        raise SkillInstallError(f"安装脚本不存在: {script}")
    _normalize_script_text(script)
    if script.suffix.lower() == ".bat":
        cmd = ["cmd", "/c", str(script), *args]
    else:
        cmd = ["bash", str(script), *args]
    logs = [f"执行: {' '.join(cmd)}"]
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    for line in output.splitlines():
        text = line.rstrip("\r\n")
        if text.strip():
            logs.append(text)
    if proc.returncode != 0:
        tail = logs[-10:] if len(logs) > 10 else logs
        detail = "\n".join(tail[1:]) if len(tail) > 1 else ""
        message = f"Skill 安装失败 (exit {proc.returncode})"
        if detail:
            message = f"{message}\n{detail}"
        raise SkillInstallError(message, logs)
    return logs


def install_product_skill(
    root: Path,
    product_id: str,
    *,
    target: str,
    skill_id: str | None = None,
) -> dict[str, Any]:
    from server.deploy.records import find_record

    record = find_record(root, product_id)
    if not record:
        raise SkillInstallError("产品未安装")

    install_dir = Path(str(record.get("installDir") or "")).expanduser()
    if not install_dir.is_dir():
        raise SkillInstallError(f"安装目录不存在: {install_dir}")

    skills = resolve_product_skills(record)
    if not skills or not skills.get("hasSkills"):
        raise SkillInstallError("该产品未提供 Skill")

    target_key = target.strip().lower()
    if target_key not in SKILL_TARGETS:
        raise SkillInstallError(f"不支持的安装目标: {target}")

    skill_item = _pick_skill_item(skills, skill_id)
    rel_script, extra_args = _resolve_script(skills, target_key)
    script = install_dir / rel_script

    args = list(extra_args)
    if target_key == "workbuddy":
        port = record.get("port")
        if port:
            args = [f"http://127.0.0.1:{port}", *args]

    logs = _run_install_script(script, args, install_dir)
    dest_hint = (
        f"~/.workbuddy/skills/{skill_item['id']}"
        if target_key == "workbuddy"
        else f"~/.cursor/skills/{skill_item['id']}"
    )
    return {
        "ok": True,
        "productId": product_id,
        "target": target_key,
        "targetLabel": SKILL_TARGETS[target_key],
        "skillId": skill_item["id"],
        "skillTitle": skill_item.get("title") or skill_item["id"],
        "skillVersion": skill_item.get("version") or "",
        "destHint": dest_hint,
        "logs": logs,
    }
