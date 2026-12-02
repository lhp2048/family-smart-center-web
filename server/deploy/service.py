from __future__ import annotations

import os
import platform
import shutil
import signal
import subprocess
import tempfile
import threading
import zipfile
from pathlib import Path
from typing import Any

from fastapi import UploadFile

from server.deploy.jobs import (
    JOB_DONE,
    JOB_FAILED,
    JobError,
    JobLogWriter,
    create_job,
    find_running_job,
    finish_job,
    get_job,
    job_log_path,
    read_job_log_lines,
)
from server.deploy.manifest import (
    ManifestError,
    find_manifest_in_zip,
    load_staging,
    new_staging_id,
    resolve_action,
    save_staging,
)
from server.deploy.paths import ensure_allowed_path
from server.deploy.records import find_record, upsert_record
from server.static_root import sync_extracted_static_into_public


class DeployError(Exception):
    def __init__(self, message: str, logs: list[str] | None = None) -> None:
        super().__init__(message)
        self.logs = logs or []


def _log(logs: list[str], message: str, job_writer: JobLogWriter | None = None) -> None:
    logs.append(message)
    if job_writer is not None:
        job_writer.write(message)


def _validate_zip_path(path: Path, logs: list[str]) -> Path:
    if not path.is_file():
        raise DeployError(f"zip 不存在: {path}", logs)
    if path.suffix.lower() != ".zip":
        raise DeployError("仅支持 .zip 压缩包", logs)
    return path.resolve()


def _save_upload(upload: UploadFile, logs: list[str], max_bytes: int = 512 * 1024 * 1024) -> Path:
    temp_dir = Path(tempfile.mkdtemp(prefix="family-portal-upload-"))
    target = temp_dir / (upload.filename or "package.zip")
    _log(logs, f"保存上传文件: {target.name}")
    total = 0
    with target.open("wb") as handle:
        while True:
            chunk = upload.file.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise DeployError("zip 文件过大", logs)
            handle.write(chunk)
    return target


def _validate_local_path(raw: str, logs: list[str]) -> Path:
    path = Path(raw).expanduser().resolve()
    try:
        ensure_allowed_path(path, "本地路径必须在当前用户目录内")
    except ValueError as exc:
        raise DeployError(str(exc), logs) from exc
    return _validate_zip_path(path, logs)


def _validate_install_dir(raw: str, logs: list[str]) -> Path:
    target = Path(raw).expanduser().resolve()
    try:
        ensure_allowed_path(target, "安装目录必须在当前用户目录内")
    except ValueError as exc:
        raise DeployError(str(exc), logs) from exc
    return target


def _self_upgrade_dir_hint(root: Path, target: Path) -> dict[str, Any] | None:
    portal_root = root.resolve()
    if target.resolve() == portal_root:
        return None
    return {
        "portalRoot": str(portal_root),
        "installDir": str(target),
        "warning": (
            f"安装目录与当前运行目录不一致：zip 将解压到 {target}，"
            f"但本页服务来自 {portal_root}。自升级后可能仍看不到新功能；"
            f"门户自升级包解析时会自动使用运行目录 {portal_root}。"
        ),
    }


def _product_installed_at(install_dir: Path, validate_files: list[str]) -> bool:
    return install_dir.is_dir() and all((install_dir / name).is_file() for name in validate_files)


def _resolve_target_install_dir(
    root: Path,
    manifest: dict[str, Any],
    record: dict[str, Any] | None,
    install_dir: str | None,
    logs: list[str],
    *,
    job_writer: JobLogWriter | None = None,
) -> tuple[Path, str]:
    explicit = install_dir.strip() if install_dir else ""
    if explicit:
        resolved = _validate_install_dir(explicit, logs)
        return resolved, "override"

    if manifest.get("selfUpgrade"):
        portal_root = root.resolve()
        _log(
            logs,
            f"门户自升级: 默认使用当前运行目录 {portal_root}（非 manifest 默认路径）",
            job_writer,
        )
        resolved = _validate_install_dir(str(portal_root), logs)
        return resolved, "self_upgrade"

    validate_files = manifest["validateFiles"]
    manifest_default = manifest["defaultInstallDir"]
    product_id = manifest["id"]

    if record and record.get("installDir"):
        record_dir = Path(str(record["installDir"])).expanduser()
        if _product_installed_at(record_dir, validate_files):
            resolved = _validate_install_dir(str(record_dir), logs)
            _log(
                logs,
                f"产品 {product_id} 已安装，使用本地记录目录: {resolved}",
                job_writer,
            )
            return resolved, "record"

    default_dir = Path(manifest_default).expanduser()
    if _product_installed_at(default_dir, validate_files):
        resolved = _validate_install_dir(manifest_default, logs)
        _log(
            logs,
            f"产品 {product_id} 已安装，使用 manifest 默认目录: {resolved}",
            job_writer,
        )
        return resolved, "default_installed"

    resolved = _validate_install_dir(manifest_default, logs)
    _log(
        logs,
        f"产品 {product_id} 未检测到已安装，使用 manifest 默认目录: {resolved}",
        job_writer,
    )
    return resolved, "default"


def _resolve_zip_source(
    root: Path,
    *,
    upload: UploadFile | None,
    local_path: str | None,
    staging_id: str | None,
    logs: list[str],
    job_writer: JobLogWriter | None = None,
) -> tuple[Path, str, bool]:
    if staging_id:
        meta = load_staging(root, staging_id)
        return Path(meta["zipPath"]), str(meta.get("zipName") or "package.zip"), False

    temp_dir: Path | None = None
    try:
        if upload is not None and upload.filename:
            zip_path = _save_upload(upload, logs)
            temp_dir = zip_path.parent
            return zip_path, upload.filename, True
        if local_path:
            zip_path = _validate_local_path(local_path.strip(), logs)
            _log(logs, f"使用本地 zip: {zip_path}", job_writer)
            return zip_path, zip_path.name, False
        raise DeployError("请选择 zip、填写本地路径，或先解析安装包", logs)
    except Exception:
        if temp_dir and temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def analyze_package(
    root: Path,
    *,
    upload: UploadFile | None = None,
    local_path: str | None = None,
) -> dict[str, Any]:
    logs: list[str] = []
    temp_dir: Path | None = None
    try:
        if upload is not None and upload.filename:
            zip_path = _save_upload(upload, logs)
            temp_dir = zip_path.parent
            zip_name = upload.filename
        elif local_path:
            zip_path = _validate_local_path(local_path.strip(), logs)
            zip_name = zip_path.name
            _log(logs, f"解析本地 zip: {zip_path}")
        else:
            raise DeployError("请选择 zip 或填写服务器本地路径", logs)

        manifest, _prefix = find_manifest_in_zip(zip_path)
        _log(
            logs,
            f"识别产品: {manifest['title']} ({manifest['id']}) v{manifest.get('version') or '?'}",
        )
        record = find_record(root, manifest["id"])
        target, install_dir_from = _resolve_target_install_dir(
            root, manifest, record, None, logs
        )
        dir_hint = _self_upgrade_dir_hint(root, target) if manifest.get("selfUpgrade") else None
        if dir_hint:
            _log(logs, f"⚠ {dir_hint['warning']}")
        suggestion = resolve_action(record)
        staging_id = new_staging_id()
        save_staging(
            root,
            staging_id,
            zip_path,
            {
                "zipName": zip_name,
                "manifest": manifest,
                "suggestedAction": suggestion["action"],
            },
        )
        if temp_dir and temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)
            temp_dir = None

        result: dict[str, Any] = {
            "ok": True,
            "stagingId": staging_id,
            "manifest": manifest,
            "existingRecord": record,
            "installDir": str(target),
            "installDirFrom": install_dir_from,
            "port": manifest.get("port"),
            "logs": logs,
            **suggestion,
        }
        if manifest.get("selfUpgrade"):
            result["portalRoot"] = str(root.resolve())
        if dir_hint:
            result["selfUpgradeDirHint"] = dir_hint
        return result
    except (DeployError, ManifestError) as exc:
        err_logs = exc.logs if isinstance(exc, DeployError) else logs
        return {"ok": False, "error": str(exc), "logs": err_logs}
    finally:
        if upload is not None:
            try:
                upload.file.close()
            except Exception:
                pass
        if temp_dir and temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)


def _backup_install_dir(target: Path) -> Path | None:
    if not target.exists():
        return None
    backup = target.parent / f".{target.name}.bak-{new_staging_id()[:8]}"
    if backup.exists():
        shutil.rmtree(backup)
    shutil.copytree(target, backup, symlinks=False)
    return backup


def _restore_install_dir(
    target: Path, backup: Path, logs: list[str] | None = None
) -> None:
    failed_aside: Path | None = None
    try:
        if target.exists():
            failed_aside = target.parent / f".{target.name}.failed-{new_staging_id()[:8]}"
            shutil.move(str(target), str(failed_aside))
        shutil.move(str(backup), str(target))
    except Exception as exc:
        raise DeployError(f"恢复原目录失败: {exc}", logs or []) from exc
    if failed_aside is not None and failed_aside.exists():
        shutil.rmtree(failed_aside, ignore_errors=True)


def _remove_backup(backup: Path | None) -> None:
    if backup is not None and backup.exists():
        shutil.rmtree(backup, ignore_errors=True)


def _extract_zip(
    zip_path: Path,
    dest: Path,
    logs: list[str],
    job_writer: JobLogWriter | None = None,
) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    _log(logs, f"解压到: {dest}", job_writer)
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(dest)


def _normalize_root(
    dest: Path,
    validate_files: list[str],
    logs: list[str],
    job_writer: JobLogWriter | None = None,
) -> None:
    missing = [name for name in validate_files if not (dest / name).is_file()]
    if not missing:
        return
    subdirs = [item for item in dest.iterdir() if item.is_dir()]
    if len(subdirs) == 1:
        nested = subdirs[0]
        nested_missing = [name for name in validate_files if not (nested / name).is_file()]
        if len(nested_missing) < len(missing):
            _log(logs, f"检测到顶层子目录，合并: {nested.name}", job_writer)
            for item in nested.iterdir():
                target = dest / item.name
                if target.exists():
                    if target.is_dir():
                        shutil.rmtree(target)
                    else:
                        target.unlink()
                shutil.move(str(item), str(dest))
            try:
                nested.rmdir()
            except OSError:
                pass
    missing = [name for name in validate_files if not (dest / name).is_file()]
    if missing:
        raise DeployError(f"解压后缺少文件: {', '.join(missing)}", logs)


def _fix_shell_scripts(
    dest: Path,
    logs: list[str],
    job_writer: JobLogWriter | None = None,
) -> None:
    candidates: list[Path] = []
    candidates.extend(dest.glob("*.sh"))
    scripts_dir = dest / "scripts"
    if scripts_dir.is_dir():
        candidates.extend(scripts_dir.glob("*.sh"))
    for script in candidates:
        raw = script.read_bytes()
        if b"\r" in raw:
            _log(logs, f"修正换行: {script.relative_to(dest)}", job_writer)
            script.write_bytes(raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n"))
        script.chmod(script.stat().st_mode | 0o111)


def _stop_port(
    port: int,
    logs: list[str],
    job_writer: JobLogWriter | None = None,
) -> None:
    if platform.system() == "Windows":
        ps = (
            f"$port = {int(port)}; $filter = 'python';"
            "$conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue;"
            "foreach ($c in $conns) {"
            "  $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue;"
            "  if (-not $p) { continue };"
            "  if ($p.Name -notlike ('*' + $filter + '*')) { continue };"
            "  Write-Output ($p.Name + '|' + $p.Id);"
            "  Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue"
            "}"
        )
        try:
            output = subprocess.check_output(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                text=True,
                stderr=subprocess.DEVNULL,
            )
        except (subprocess.CalledProcessError, FileNotFoundError):
            return
        for line in output.splitlines():
            line = line.strip()
            if "|" not in line:
                continue
            name, pid = line.split("|", 1)
            _log(logs, f"停止 Windows 端口 {port} 进程 {name} PID={pid}", job_writer)
        return

    try:
        output = subprocess.check_output(
            ["lsof", "-ti", f"tcp:{port}"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return
    pids = [item.strip() for item in output.split() if item.strip().isdigit()]
    if not pids:
        return
    _log(logs, f"停止端口 {port} 进程: {', '.join(pids)}", job_writer)
    for pid in pids:
        try:
            os.kill(int(pid), signal.SIGTERM)
        except OSError:
            pass


def _run_script(
    script: Path,
    args: list[str],
    cwd: Path,
    logs: list[str],
    job_writer: JobLogWriter | None = None,
) -> None:
    if not script.is_file():
        raise DeployError(f"未找到脚本: {script}", logs)
    if script.suffix.lower() == ".bat":
        cmd = ["cmd", "/c", str(script), *args]
    else:
        cmd = ["sh", str(script), *args]
    _log(logs, "执行: " + " ".join(cmd), job_writer)
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        text = line.rstrip("\r\n")
        if text.strip():
            _log(logs, text, job_writer)
    return_code = proc.wait()
    if return_code != 0:
        raise DeployError(f"脚本失败 ({return_code}): {script.name}", logs)


def _service_mode(platform_cfg: dict[str, Any]) -> bool:
    return bool(platform_cfg.get("serviceScript"))


def post_extract_service_plan(system: str, *, self_upgrade: bool, action: str) -> str:
    if self_upgrade:
        return "schedule"
    if action == "upgrade":
        return "install_then_restart"
    return "install"


def _install_args(platform_cfg: dict[str, Any], service_port: int | None) -> list[str]:
    return ["install"] if _service_mode(platform_cfg) else []


def _restart_args(platform_cfg: dict[str, Any], service_port: int | None) -> list[str]:
    return ["restart"] if _service_mode(platform_cfg) else []


def _resolve_platform_script(
    platform_cfg: dict[str, Any], role: str, fallback: str
) -> str:
    service_script = platform_cfg.get("serviceScript")
    if service_script:
        return str(service_script)
    named = platform_cfg.get(f"{role}Script")
    if named:
        return str(named)
    return fallback


SELF_UPGRADE_DELAY_SEC = 3


def _spawn_detached(cmd: list[str], *, cwd: Path) -> None:
    kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if platform.system() == "Windows":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        flags |= getattr(subprocess, "DETACHED_PROCESS", 0)
        if flags:
            kwargs["creationflags"] = flags
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)


def _quote_posix(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def build_unix_self_upgrade_script(
    *,
    target: Path,
    script: Path,
    install_args: list[str],
    restart_args: list[str],
    delay_sec: int,
    runner: Path,
) -> str:
    """Background Mac/Linux self-upgrade: install, then always restart."""
    install_cmd = " ".join([_quote_posix(str(script)), *map(_quote_posix, install_args)])
    restart_cmd = " ".join([_quote_posix(str(script)), *map(_quote_posix, restart_args)])
    return (
        "#!/bin/sh\n"
        "set -eu\n"
        f"sleep {int(delay_sec)}\n"
        f"cd {_quote_posix(str(target))}\n"
        f"sh {install_cmd} || echo 'install failed, continue restart'\n"
        f"sh {restart_cmd}\n"
        f"rm -f {_quote_posix(str(runner))}\n"
    )


def _schedule_self_upgrade_restart(
    target: Path,
    platform_cfg: dict[str, Any],
    service_port: int | None,
    logs: list[str],
    job_writer: JobLogWriter | None = None,
) -> bool:
    system = platform.system().lower()
    install_args = _install_args(platform_cfg, service_port)
    restart_args = _restart_args(platform_cfg, service_port)

    if system == "windows":
        script_name = _resolve_platform_script(platform_cfg, "install", "service.bat")
        script = target / script_name
        if not script.is_file():
            _log(logs, f"自升级: 未找到 {script_name}，请手动 service.bat restart", job_writer)
            return False
        runner = target / "data" / ".portal_self_upgrade_restart.bat"
        runner.parent.mkdir(parents=True, exist_ok=True)
        install_line = " ".join([f'call "{script}"', *install_args])
        restart_line = " ".join([f'call "{script}"', *restart_args])
        runner.write_text(
            "@echo off\r\n"
            f"timeout /t {SELF_UPGRADE_DELAY_SEC} /nobreak >nul\r\n"
            f'cd /d "{target}"\r\n'
            f"{install_line}\r\n"
            f"{restart_line}\r\n"
            'del /f /q "%~f0"\r\n',
            encoding="utf-8",
        )
        _spawn_detached(["cmd", "/c", str(runner)], cwd=target)
    elif system in ("darwin", "linux"):
        script_name = _resolve_platform_script(platform_cfg, "install", "service.sh")
        script = target / script_name
        if not script.is_file():
            _log(logs, f"自升级: 未找到 {script_name}，请手动 ./service.sh restart", job_writer)
            return False
        runner = target / "data" / ".portal_self_upgrade_restart.sh"
        runner.parent.mkdir(parents=True, exist_ok=True)
        runner.write_text(
            build_unix_self_upgrade_script(
                target=target,
                script=script,
                install_args=install_args,
                restart_args=restart_args,
                delay_sec=SELF_UPGRADE_DELAY_SEC,
                runner=runner,
            ),
            encoding="utf-8",
        )
        runner.chmod(runner.stat().st_mode | 0o111)
        _spawn_detached(["sh", str(runner)], cwd=target)
    else:
        _log(logs, f"自升级: 平台 {system} 不支持自动重启，请手动重启服务", job_writer)
        return False

    _log(
        logs,
        "门户自升级: 约 "
        f"{SELF_UPGRADE_DELAY_SEC} 秒后后台执行 install + restart（页面可能短暂断开，请稍候刷新）",
        job_writer,
    )
    return True


def apply_package(
    root: Path,
    *,
    staging_id: str | None = None,
    upload: UploadFile | None = None,
    local_path: str | None = None,
    upload_path: str | None = None,
    install_dir: str,
    port: int | None = None,
    action: str | None = None,
    job_writer: JobLogWriter | None = None,
) -> dict[str, Any]:
    logs: list[str] = []
    try:
        if upload_path and not local_path:
            local_path = upload_path
        zip_path, zip_name, _temp = _resolve_zip_source(
            root,
            upload=upload,
            local_path=local_path,
            staging_id=staging_id,
            logs=logs,
            job_writer=job_writer,
        )
        manifest, _prefix = find_manifest_in_zip(zip_path)
        record = find_record(root, manifest["id"])
        target, _install_dir_from = _resolve_target_install_dir(
            root, manifest, record, install_dir, logs, job_writer=job_writer
        )
        dir_hint = _self_upgrade_dir_hint(root, target) if manifest.get("selfUpgrade") else None
        if dir_hint:
            _log(logs, f"⚠ {dir_hint['warning']}", job_writer)

        self_upgrade = bool(manifest.get("selfUpgrade"))
        if self_upgrade:
            portal_root = root.resolve()
            if target.resolve() != portal_root:
                _log(
                    logs,
                    f"门户自升级: 安装目录 {target} 与当前运行目录 {portal_root} 不一致，"
                    f"已自动改为 {portal_root} 以确保更新生效",
                    job_writer,
                )
                target = portal_root

        suggestion = resolve_action(record)
        final_action = action or suggestion["action"]
        if final_action not in ("install", "upgrade"):
            raise DeployError("action 必须是 install 或 upgrade", logs)
        if action and action != suggestion["action"]:
            raise DeployError(
                f"action 与记录建议不一致：需要 {suggestion['action']}，收到 {action}",
                logs,
            )

        service_port = port or manifest.get("port") or 0
        if service_port:
            service_port = int(service_port)

        if self_upgrade:
            _log(
                logs,
                "门户自升级: 跳过停止当前端口，解压后将后台自动 install + restart。",
                job_writer,
            )
        elif service_port:
            _stop_port(service_port, logs, job_writer)

        _log(logs, suggestion["message"], job_writer)
        _log(logs, f"执行: {final_action}", job_writer)

        backup: Path | None = None
        try:
            if final_action == "upgrade":
                backup = _backup_install_dir(target)
            _extract_zip(zip_path, target, logs, job_writer)
            _normalize_root(target, manifest["validateFiles"], logs, job_writer)
            _fix_shell_scripts(target, logs, job_writer)
            if self_upgrade and sync_extracted_static_into_public(target):
                _log(
                    logs,
                    "门户自升级: 已把新页面同步到 public/，避免仍显示旧卡片",
                    job_writer,
                )

            system = platform.system().lower()
            platform_cfg = (manifest.get("platforms") or {}).get(
                "darwin" if system == "darwin" else "windows" if system == "windows" else system
            )
            fallback = "service.bat" if system == "windows" else "service.sh"
            script_name = (
                _resolve_platform_script(platform_cfg, "install", fallback)
                if platform_cfg
                else fallback
            )
            if not (target / script_name).is_file():
                raise DeployError(
                    f"解压后缺少当前系统维护脚本: {script_name}", logs
                )
            restarted = False
            plan = post_extract_service_plan(
                system, self_upgrade=self_upgrade, action=final_action
            )
            if plan == "schedule":
                if platform_cfg:
                    restarted = _schedule_self_upgrade_restart(
                        target, platform_cfg, service_port, logs, job_writer
                    )
            elif plan in ("install", "install_then_restart") and platform_cfg:
                install_name = _resolve_platform_script(platform_cfg, "install", fallback)
                install_script = target / install_name
                if install_script.is_file():
                    install_args = _install_args(platform_cfg, service_port)
                    _run_script(install_script, install_args, target, logs, job_writer)
                    if plan == "install_then_restart":
                        restart_name = _resolve_platform_script(
                            platform_cfg, "restart", install_name
                        )
                        restart_script = target / restart_name
                        restart_args = _restart_args(platform_cfg, service_port)
                        if restart_script.is_file():
                            _run_script(
                                restart_script, restart_args, target, logs, job_writer
                            )
                            restarted = True
            else:
                _log(logs, f"当前平台 {system}: 已完成解压。", job_writer)

            saved = upsert_record(
                root,
                manifest,
                install_dir=str(target),
                port=service_port,
                zip_name=zip_name,
                action=final_action,
            )
        except Exception:
            if backup is not None and backup.exists():
                _restore_install_dir(target, backup, logs)
                _log(logs, "更新失败，已恢复原目录", job_writer)
            raise
        _remove_backup(backup)

        return {
            "ok": True,
            "action": final_action,
            "actionLabel": (
                suggestion["actionLabel"]
                if final_action == suggestion["action"]
                else ("更新" if final_action == "upgrade" else "安装")
            ),
            "manifest": manifest,
            "record": saved,
            "installDir": str(target),
            "port": service_port,
            "restarted": restarted,
            "selfUpgrade": self_upgrade,
            "restartScheduled": self_upgrade and restarted,
            "logs": logs,
        }
    except (DeployError, ManifestError) as exc:
        err_logs = exc.logs if isinstance(exc, DeployError) else logs
        return {"ok": False, "error": str(exc), "logs": err_logs}


def _run_apply_job(root: Path, job_id: str, params: dict[str, Any]) -> None:
    writer = JobLogWriter(job_log_path(root, job_id))
    try:
        _log([], "任务已开始…", writer)
        result = apply_package(root, job_writer=writer, **params)
        if result.get("ok"):
            _log([], "任务完成。", writer)
            finish_job(root, job_id, status=JOB_DONE, result=result)
        else:
            error = str(result.get("error") or "安装失败")
            _log([], error, writer)
            finish_job(root, job_id, status=JOB_FAILED, result=result, error=error)
    except Exception as exc:
        _log([], f"任务异常: {exc}", writer)
        finish_job(root, job_id, status=JOB_FAILED, error=str(exc))
    finally:
        writer.close()


def start_apply_job(
    root: Path,
    *,
    staging_id: str | None = None,
    local_path: str | None = None,
    upload_path: str | None = None,
    install_dir: str,
    port: int | None = None,
    action: str | None = None,
) -> dict[str, Any]:
    params = {
        "staging_id": staging_id,
        "local_path": local_path,
        "upload_path": upload_path,
        "install_dir": install_dir,
        "port": port,
        "action": action,
    }
    try:
        job_id = create_job(root, request=params)
    except JobError as exc:
        active = find_running_job(root)
        if active:
            return {
                "ok": True,
                "jobId": active["jobId"],
                "status": "running",
                "message": str(exc),
                "resumed": True,
            }
        return {"ok": False, "error": str(exc)}

    thread = threading.Thread(
        target=_run_apply_job,
        args=(root, job_id, params),
        daemon=True,
        name=f"deploy-apply-{job_id[:8]}",
    )
    thread.start()
    return {
        "ok": True,
        "jobId": job_id,
        "status": "running",
        "message": "安装任务已提交，请查看下方日志。",
    }


def summarize_deploy_job(root: Path, meta: dict[str, Any]) -> dict[str, Any]:
    request = meta.get("request") if isinstance(meta.get("request"), dict) else {}
    action = str(request.get("action") or "")
    summary: dict[str, Any] = {
        "jobId": meta.get("jobId", ""),
        "status": meta.get("status", ""),
        "createdAt": meta.get("createdAt", ""),
        "action": action,
        "actionLabel": "更新" if action == "upgrade" else ("安装" if action == "install" else ""),
        "installDir": str(request.get("install_dir") or ""),
    }
    manifest: dict[str, Any] | None = None
    staging_id = request.get("staging_id")
    if staging_id:
        try:
            staging = load_staging(root, str(staging_id))
            if isinstance(staging.get("manifest"), dict):
                manifest = staging["manifest"]
        except (ManifestError, OSError, KeyError, TypeError):
            manifest = None
    if manifest is None:
        result = meta.get("result")
        if isinstance(result, dict) and isinstance(result.get("manifest"), dict):
            manifest = result["manifest"]
    if manifest:
        summary["productId"] = manifest.get("id") or ""
        summary["productTitle"] = manifest.get("title") or ""
        summary["version"] = manifest.get("version") or ""
    return summary


def get_active_deploy_job(root: Path) -> dict[str, Any] | None:
    active = find_running_job(root)
    if not active:
        return None
    return summarize_deploy_job(root, active)


def get_apply_job_status(root: Path, job_id: str, *, log_offset: int = 0) -> dict[str, Any]:
    meta = get_job(root, job_id)
    if meta is None:
        return {"ok": False, "error": "任务不存在"}

    lines, total_lines = read_job_log_lines(root, job_id, log_offset)
    payload: dict[str, Any] = {
        "ok": True,
        "jobId": job_id,
        "status": meta.get("status"),
        "createdAt": meta.get("createdAt"),
        "updatedAt": meta.get("updatedAt"),
        "summary": summarize_deploy_job(root, meta),
        "logLines": lines,
        "logOffset": total_lines,
        "done": meta.get("status") in (JOB_DONE, JOB_FAILED),
    }
    if meta.get("status") == JOB_DONE and isinstance(meta.get("result"), dict):
        payload["result"] = meta["result"]
    if meta.get("status") == JOB_FAILED:
        payload["error"] = meta.get("error") or ""
        if isinstance(meta.get("result"), dict):
            payload["result"] = meta["result"]
    return payload
