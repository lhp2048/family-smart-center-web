from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_JOB_LOCK = threading.Lock()

JOB_RUNNING = "running"
JOB_DONE = "done"
JOB_FAILED = "failed"


class JobError(Exception):
    pass


def jobs_dir(root: Path) -> Path:
    from server.runtime_paths import portal_runtime_data

    path = portal_runtime_data(root) / "jobs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def job_meta_path(root: Path, job_id: str) -> Path:
    return jobs_dir(root) / f"{job_id}.json"


def job_log_path(root: Path, job_id: str) -> Path:
    return jobs_dir(root) / f"{job_id}.log"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_meta(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _save_meta(path: Path, meta: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def find_running_job(root: Path) -> dict[str, Any] | None:
    directory = jobs_dir(root)
    if not directory.is_dir():
        return None
    running: list[dict[str, Any]] = []
    for path in directory.glob("*.json"):
        try:
            meta = _load_meta(path)
        except (OSError, json.JSONDecodeError):
            continue
        if meta.get("status") == JOB_RUNNING:
            running.append(meta)
    if not running:
        return None
    running.sort(key=lambda item: item.get("createdAt") or "", reverse=True)
    return running[0]


def create_job(root: Path, *, request: dict[str, Any]) -> str:
    with _JOB_LOCK:
        active = find_running_job(root)
        if active:
            raise JobError(f"已有安装任务进行中: {active.get('jobId')}")

        job_id = uuid.uuid4().hex
        directory = jobs_dir(root)
        directory.mkdir(parents=True, exist_ok=True)
        meta = {
            "jobId": job_id,
            "status": JOB_RUNNING,
            "createdAt": _now_iso(),
            "updatedAt": _now_iso(),
            "request": request,
            "result": None,
            "error": "",
        }
        _save_meta(job_meta_path(root, job_id), meta)
        job_log_path(root, job_id).write_text("", encoding="utf-8")
        return job_id


def finish_job(
    root: Path,
    job_id: str,
    *,
    status: str,
    result: dict[str, Any] | None = None,
    error: str = "",
) -> None:
    path = job_meta_path(root, job_id)
    if not path.is_file():
        return
    with _JOB_LOCK:
        meta = _load_meta(path)
        meta["status"] = status
        meta["updatedAt"] = _now_iso()
        meta["result"] = result
        meta["error"] = error
        _save_meta(path, meta)


def get_job(root: Path, job_id: str) -> dict[str, Any] | None:
    path = job_meta_path(root, job_id)
    if not path.is_file():
        return None
    try:
        return _load_meta(path)
    except (OSError, json.JSONDecodeError):
        return None


def read_job_log_lines(root: Path, job_id: str, from_line: int = 0) -> tuple[list[str], int]:
    path = job_log_path(root, job_id)
    if not path.is_file():
        return [], from_line
    text = path.read_text(encoding="utf-8")
    if not text:
        return [], 0
    lines = text.splitlines()
    if from_line < 0:
        from_line = 0
    if from_line >= len(lines):
        return [], len(lines)
    return lines[from_line:], len(lines)


class JobLogWriter:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._handle = path.open("a", encoding="utf-8", buffering=1)

    def write(self, message: str) -> None:
        self._handle.write(message + "\n")
        self._handle.flush()

    def close(self) -> None:
        try:
            self._handle.close()
        except OSError:
            pass
