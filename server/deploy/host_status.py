from __future__ import annotations

import os
import platform
import re
import shutil
import socket
import subprocess
import time
import ctypes
from datetime import datetime
from pathlib import Path
from typing import Any

# Process start time for portal uptime (set once at import / app boot).
PORTAL_STARTED_AT = time.time()


def mark_portal_started(ts: float | None = None) -> None:
    global PORTAL_STARTED_AT
    PORTAL_STARTED_AT = float(ts if ts is not None else time.time())


def _cpu_count() -> int:
    return max(1, os.cpu_count() or 1)


def _cpu_load() -> dict[str, Any]:
    """Approximate CPU pressure via load average (Unix). Windows returns nulls."""
    try:
        load1, load5, load15 = os.getloadavg()
    except (AttributeError, OSError):
        return {
            "load1": None,
            "load5": None,
            "load15": None,
            "percent": None,
            "cores": _cpu_count(),
        }
    cores = _cpu_count()
    percent = round(min(100.0, (float(load1) / float(cores)) * 100.0), 1)
    return {
        "load1": round(float(load1), 2),
        "load5": round(float(load5), 2),
        "load15": round(float(load15), 2),
        "percent": percent,
        "cores": cores,
    }


def _parse_vm_stat(text: str) -> dict[str, int]:
    page_size = 4096
    values: dict[str, int] = {}
    for line in text.splitlines():
        if "page size of" in line:
            match = re.search(r"page size of\s+(\d+)", line)
            if match:
                page_size = int(match.group(1))
        if ":" not in line:
            continue
        key, raw = line.split(":", 1)
        digits = "".join(ch for ch in raw if ch.isdigit())
        if digits:
            values[key.strip().strip('"')] = int(digits)
    values["_page_size"] = page_size
    return values


def _darwin_memsize_bytes() -> int | None:
    """Prefer ctypes sysctlbyname; fall back to sysctl CLI."""
    try:
        libc = ctypes.CDLL("/usr/lib/libc.dylib")
        memsize = ctypes.c_uint64(0)
        size = ctypes.c_size_t(ctypes.sizeof(memsize))
        if libc.sysctlbyname(b"hw.memsize", ctypes.byref(memsize), ctypes.byref(size), None, 0) == 0:
            value = int(memsize.value)
            if value > 0:
                return value
    except Exception:
        pass
    try:
        raw = subprocess.check_output(
            ["sysctl", "-n", "hw.memsize"],
            text=True,
            timeout=2,
            stderr=subprocess.DEVNULL,
        ).strip()
        value = int(raw)
        return value if value > 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _memory_darwin() -> dict[str, Any] | None:
    try:
        vm = _parse_vm_stat(
            subprocess.check_output(["vm_stat"], text=True, timeout=2, stderr=subprocess.DEVNULL)
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return None

    page = int(vm.get("_page_size") or 4096)
    free = int(vm.get("Pages free", 0))
    speculative = int(vm.get("Pages speculative", 0))
    inactive = int(vm.get("Pages inactive", 0))
    active = int(vm.get("Pages active", 0))
    wired = int(vm.get("Pages wired down", 0))
    compressed = int(vm.get("Pages occupied by compressor", 0))
    purgeable = int(vm.get("Pages purgeable", 0))

    # Align with Activity Monitor style: app memory ≈ active + wired + compressor.
    used_pages = active + wired + compressed
    available_pages = free + speculative + inactive + purgeable
    used = used_pages * page
    available = available_pages * page

    total = _darwin_memsize_bytes()
    if total is None:
        # Fallback when sysctl is blocked: reconstruct from page counts.
        total = (free + active + inactive + speculative + wired + compressed) * page
    if total <= 0:
        return None

    used = min(used, total)
    available = max(0, total - used)
    percent = round((used / total) * 100.0, 1)
    return {
        "totalBytes": total,
        "usedBytes": used,
        "availableBytes": available,
        "percent": percent,
    }


def _memory_linux() -> dict[str, Any] | None:
    try:
        info: dict[str, int] = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if ":" not in line:
                continue
            key, raw = line.split(":", 1)
            parts = raw.split()
            if not parts:
                continue
            info[key] = int(parts[0]) * 1024  # kB -> bytes
        total = info.get("MemTotal", 0)
        available = info.get("MemAvailable")
        if available is None:
            available = info.get("MemFree", 0) + info.get("Buffers", 0) + info.get("Cached", 0)
        used = max(0, total - available)
        percent = round((used / total) * 100.0, 1) if total else None
        return {
            "totalBytes": total,
            "usedBytes": used,
            "availableBytes": available,
            "percent": percent,
        }
    except (OSError, ValueError):
        return None


def _memory_windows() -> dict[str, Any] | None:
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return None
        total = int(stat.ullTotalPhys)
        available = int(stat.ullAvailPhys)
        used = max(0, total - available)
        return {
            "totalBytes": total,
            "usedBytes": used,
            "availableBytes": available,
            "percent": float(stat.dwMemoryLoad),
        }
    except Exception:
        return None


def _memory() -> dict[str, Any] | None:
    system = platform.system()
    if system == "Darwin":
        return _memory_darwin()
    if system == "Linux":
        return _memory_linux()
    if system == "Windows":
        return _memory_windows()
    return None


def _disk_path() -> Path:
    home = Path.home()
    try:
        return home.resolve()
    except OSError:
        return Path("/")


def _disk() -> dict[str, Any] | None:
    path = _disk_path()
    try:
        usage = shutil.disk_usage(str(path))
        percent = round((usage.used / usage.total) * 100.0, 1) if usage.total else None
        return {
            "path": str(path),
            "totalBytes": int(usage.total),
            "usedBytes": int(usage.used),
            "freeBytes": int(usage.free),
            "percent": percent,
        }
    except OSError:
        return None


def _system_label() -> str:
    system = platform.system()
    if system == "Darwin":
        ver = platform.mac_ver()[0] or platform.release()
        return f"macOS {ver}".strip()
    if system == "Windows":
        return f"Windows {platform.release()}".strip()
    if system == "Linux":
        return f"Linux {platform.release()}".strip()
    return f"{system} {platform.release()}".strip()


def build_host_status() -> dict[str, Any]:
    now = time.time()
    uptime_sec = max(0, int(now - PORTAL_STARTED_AT))
    return {
        "hostname": socket.gethostname(),
        "system": _system_label(),
        "platform": platform.system(),
        "arch": platform.machine(),
        "localTime": datetime.now().astimezone().isoformat(timespec="seconds"),
        "portalUptimeSec": uptime_sec,
        "cpu": _cpu_load(),
        "memory": _memory(),
        "disk": _disk(),
    }
