from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from pathlib import Path
from typing import Callable, TypeVar

T = TypeVar("T")

FS_PROBE_TIMEOUT_SEC = 0.8


def call_with_timeout(
    func: Callable[[], T],
    *,
    timeout: float = FS_PROBE_TIMEOUT_SEC,
    default: T,
) -> T:
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(func)
        try:
            return future.result(timeout=timeout)
        except (FuturesTimeout, OSError, ValueError):
            return default
        except Exception:
            return default


def is_dir_fast(path: Path, *, timeout: float = FS_PROBE_TIMEOUT_SEC) -> bool:
    return call_with_timeout(path.is_dir, timeout=timeout, default=False)


def is_file_fast(path: Path, *, timeout: float = FS_PROBE_TIMEOUT_SEC) -> bool:
    return call_with_timeout(path.is_file, timeout=timeout, default=False)
