from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("config root must be an object")
    return data


def validate_config(data: dict[str, Any]) -> None:
    if data.get("defaultHome") not in ("marketing", "portal"):
        raise ValueError("defaultHome must be 'marketing' or 'portal'")
    if "products" not in data:
        return
    products = data.get("products")
    if products is None:
        return
    if not isinstance(products, list):
        raise ValueError("products must be an array")
    for product in products:
        if not isinstance(product, dict):
            raise ValueError("each product must be an object")
        if not product.get("id") or not product.get("title"):
            raise ValueError("product requires id and title")
        entries = product.get("entries", [])
        if not isinstance(entries, list):
            raise ValueError("product.entries must be an array")
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("each entry must be an object")
            if not entry.get("label") or not entry.get("url"):
                raise ValueError("entry requires label and url")


def ensure_config(config_path: Path, example_path: Path) -> None:
    if not config_path.is_file() and example_path.is_file():
        config_path.write_text(example_path.read_text(encoding="utf-8"), encoding="utf-8")


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=".site-config.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
