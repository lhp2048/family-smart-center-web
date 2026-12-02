from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from server.deploy.manifest import MANIFEST_FILENAME, ManifestError, normalize_manifest
from server.deploy.records import load_store
from server.deploy.service import (
    DeployError,
    _quote_posix,
    _restart_args,
    _resolve_platform_script,
    _run_script,
    _spawn_detached,
)
from server.deploy.fs_probe import is_dir_fast, is_file_fast

PORTAL_PRODUCT_ID = "family_smart_center_web"
RESTART_DELAY_SEC = 2


class RestartError(Exception):
    def __init__(self, message: str, logs: list[str] | None = None) -> None:
        super().__init__(message)
        self.logs = logs or []


def _read_manifest(install_dir: Path) -> dict[str, Any] | None:
    manifest_path = install_dir / MANIFEST_FILENAME
    if not is_file_fast(manifest_path):
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return normalize_manifest(data)
    except (OSError, json.JSONDecodeError, ManifestError):
        return None


def _platform_cfg(manifest: dict[str, Any]) -> dict[str, Any] | None:
    import platform

    system = platform.system().lower()
    key = "darwin" if system == "darwin" else "windows" if system == "windows" else system
    cfg = (manifest.get("platforms") or {}).get(key)
    return cfg if isinstance(cfg, dict) else None


def _service_script(target: Path, platform_cfg: dict[str, Any]) -> Path | None:
    script_name = _resolve_platform_script(platform_cfg, "install", "service.sh")
    script = target / script_name
    return script if is_file_fast(script) else None


def _restart_script(target: Path, platform_cfg: dict[str, Any]) -> Path | None:
    return _service_script(target, platform_cfg)


def _stop_args(platform_cfg: dict[str, Any], service_port: int | None) -> list[str]:
    return ["stop"]


def _can_manage_service(install_dir: Path, manifest: dict[str, Any] | None) -> bool:
    if not is_dir_fast(install_dir) or not manifest:
        return False
    platform_cfg = _platform_cfg(manifest)
    if not platform_cfg:
        return False
    return _service_script(install_dir, platform_cfg) is not None


def _can_restart(install_dir: Path, manifest: dict[str, Any] | None) -> bool:
    return _can_manage_service(install_dir, manifest)


def _is_portal_self(root: Path, product_id: str, install_dir: Path) -> bool:
    if product_id != PORTAL_PRODUCT_ID:
        return False
    try:
        return install_dir.expanduser().resolve() == root.resolve()
    except OSError:
        return str(install_dir.expanduser()) == str(root)


def build_unix_portal_service_script(
    *,
    target: Path,
    script: Path,
    action_args: list[str],
    delay_sec: int,
    runner: Path,
) -> str:
    """Background Mac/Linux portal restart/stop via sh (not bash)."""
    action_cmd = " ".join(
        [_quote_posix(str(script)), *map(_quote_posix, action_args)]
    )
    return (
        "#!/bin/sh\n"
        "set -eu\n"
        f"sleep {int(delay_sec)}\n"
        f"cd {_quote_posix(str(target))}\n"
        f"sh {action_cmd}\n"
        f"rm -f {_quote_posix(str(runner))}\n"
    )


def _schedule_portal_service_action(
    target: Path,
    platform_cfg: dict[str, Any],
    service_port: int | None,
    action_args: list[str],
    logs: list[str],
    *,
    runner_prefix: str,
) -> None:
    import platform

    system = platform.system().lower()
    script_name = _resolve_platform_script(platform_cfg, "install", "service.sh")

    if system == "windows":
        script = target / script_name
        if not is_file_fast(script):
            raise RestartError(f"未找到 {script_name}", logs)
        runner = target / "data" / f".portal_{runner_prefix}.bat"
        runner.parent.mkdir(parents=True, exist_ok=True)
        action_line = " ".join([f'call "{script}"', *action_args])
        runner.write_text(
            "@echo off\r\n"
            f"timeout /t {RESTART_DELAY_SEC} /nobreak >nul\r\n"
            f'cd /d "{target}"\r\n'
            f"{action_line}\r\n"
            'del /f /q "%~f0"\r\n',
            encoding="utf-8",
        )
        _spawn_detached(["cmd", "/c", str(runner)], cwd=target)
    elif system in ("darwin", "linux"):
        script = target / script_name
        if not is_file_fast(script):
            raise RestartError(f"未找到 {script_name}", logs)
        runner = target / "data" / f".portal_{runner_prefix}.sh"
        runner.parent.mkdir(parents=True, exist_ok=True)
        runner.write_text(
            build_unix_portal_service_script(
                target=target,
                script=script,
                action_args=action_args,
                delay_sec=RESTART_DELAY_SEC,
                runner=runner,
            ),
            encoding="utf-8",
        )
        runner.chmod(0o755)
        _spawn_detached(["sh", str(runner)], cwd=target)
    else:
        raise RestartError(f"当前平台不支持远程操作: {system}", logs)


def _schedule_portal_restart(
    target: Path,
    platform_cfg: dict[str, Any],
    service_port: int | None,
    logs: list[str],
) -> None:
    _schedule_portal_service_action(
        target,
        platform_cfg,
        service_port,
        _restart_args(platform_cfg, service_port),
        logs,
        runner_prefix="settings_restart",
    )


def _schedule_portal_stop(
    target: Path,
    platform_cfg: dict[str, Any],
    service_port: int | None,
    logs: list[str],
) -> None:
    _schedule_portal_service_action(
        target,
        platform_cfg,
        service_port,
        _stop_args(platform_cfg, service_port),
        logs,
        runner_prefix="settings_stop",
    )


def restart_fields_for_record(root: Path, record: dict[str, Any]) -> dict[str, Any]:
    install_dir = Path(str(record.get("installDir") or "")).expanduser()
    manifest = _read_manifest(install_dir)
    product_id = str(record.get("productId") or "")
    is_portal = _is_portal_self(root, product_id, install_dir)
    dev_mode = os.environ.get("PORTAL_DEV", "") == "1"
    can_manage = _can_manage_service(install_dir, manifest)
    if dev_mode and is_portal:
        can_manage = False
    return {
        "isPortal": is_portal,
        "canRestart": can_manage,
        "canStop": can_manage,
        "devMode": dev_mode and is_portal,
    }


def list_restartable_services(root: Path) -> list[dict[str, Any]]:
    """Lightweight service list; no HTTP health probes."""
    items: list[dict[str, Any]] = []
    for record in load_store(root)["records"]:
        install_dir = Path(str(record.get("installDir") or "")).expanduser()
        manifest = _read_manifest(install_dir)
        fields = restart_fields_for_record(root, record)
        items.append(
            {
                "productId": record.get("productId"),
                "title": record.get("title"),
                "subtitle": record.get("subtitle") or (manifest.get("subtitle") if manifest else ""),
                "port": record.get("port"),
                "running": None,
                "installed": bool(manifest and is_dir_fast(install_dir)),
                "installDir": str(install_dir),
                **fields,
            }
        )
    return items


def restart_product_service(root: Path, product_id: str) -> dict[str, Any]:
    from server.deploy.records import list_installed

    logs: list[str] = []
    record = next(
        (item for item in list_installed(root) if item.get("productId") == product_id),
        None,
    )
    if not record:
        record = next(
            (item for item in load_store(root)["records"] if item.get("productId") == product_id),
            None,
        )
    if not record:
        raise RestartError(f"未找到产品: {product_id}", logs)

    install_dir = Path(str(record.get("installDir") or "")).expanduser()
    manifest = _read_manifest(install_dir)
    if not manifest:
        raise RestartError("安装目录缺少 family-product.json", logs)

    platform_cfg = _platform_cfg(manifest)
    if not platform_cfg:
        raise RestartError("manifest 未配置当前平台的 service 脚本", logs)

    restart_script = _restart_script(install_dir, platform_cfg)
    if not restart_script:
        raise RestartError("未找到 service 重启脚本", logs)

    service_port = record.get("port")
    if service_port is not None:
        service_port = int(service_port)

    is_portal = _is_portal_self(root, product_id, install_dir)
    dev_mode = os.environ.get("PORTAL_DEV", "") == "1"
    if dev_mode and is_portal:
        raise RestartError("开发模式请手动重启 scripts/dev.sh 或 dev.bat", logs)

    logs.append(f"重启: {record.get('title') or product_id}")
    logs.append(f"目录: {install_dir}")

    if is_portal:
        _schedule_portal_restart(install_dir, platform_cfg, service_port, logs)
        logs.append(f"{RESTART_DELAY_SEC} 秒后后台重启门户（页面可能短暂断开）")
        return {
            "ok": True,
            "productId": product_id,
            "restartScheduled": True,
            "message": "门户重启已提交，请稍候刷新页面",
            "logs": logs,
        }

    restart_args = _restart_args(platform_cfg, service_port)
    try:
        _run_script(restart_script, restart_args, install_dir, logs)
    except DeployError as exc:
        raise RestartError(str(exc), exc.logs or logs) from exc

    return {
        "ok": True,
        "productId": product_id,
        "restartScheduled": False,
        "message": "服务已重启",
        "logs": logs,
    }


def stop_product_service(root: Path, product_id: str) -> dict[str, Any]:
    from server.deploy.records import list_installed

    logs: list[str] = []
    record = next(
        (item for item in list_installed(root) if item.get("productId") == product_id),
        None,
    )
    if not record:
        record = next(
            (item for item in load_store(root)["records"] if item.get("productId") == product_id),
            None,
        )
    if not record:
        raise RestartError(f"未找到产品: {product_id}", logs)

    install_dir = Path(str(record.get("installDir") or "")).expanduser()
    manifest = _read_manifest(install_dir)
    if not manifest:
        raise RestartError("安装目录缺少 family-product.json", logs)

    platform_cfg = _platform_cfg(manifest)
    if not platform_cfg:
        raise RestartError("manifest 未配置当前平台的 service 脚本", logs)

    service_script = _service_script(install_dir, platform_cfg)
    if not service_script:
        raise RestartError("未找到 service 脚本", logs)

    service_port = record.get("port")
    if service_port is not None:
        service_port = int(service_port)

    is_portal = _is_portal_self(root, product_id, install_dir)
    dev_mode = os.environ.get("PORTAL_DEV", "") == "1"
    if dev_mode and is_portal:
        raise RestartError("开发模式请手动停止 scripts/dev.sh 或 dev.bat", logs)

    logs.append(f"停止: {record.get('title') or product_id}")
    logs.append(f"目录: {install_dir}")

    if is_portal:
        _schedule_portal_stop(install_dir, platform_cfg, service_port, logs)
        logs.append(f"{RESTART_DELAY_SEC} 秒后后台停止门户（页面可能短暂断开）")
        return {
            "ok": True,
            "productId": product_id,
            "stopScheduled": True,
            "message": "门户停止已提交，请稍候",
            "logs": logs,
        }

    stop_args = _stop_args(platform_cfg, service_port)
    try:
        _run_script(service_script, stop_args, install_dir, logs)
    except DeployError as exc:
        raise RestartError(str(exc), exc.logs or logs) from exc

    return {
        "ok": True,
        "productId": product_id,
        "stopScheduled": False,
        "message": "服务已停止",
        "logs": logs,
    }
