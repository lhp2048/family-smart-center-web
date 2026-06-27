from __future__ import annotations

from pathlib import Path
from typing import Any

from server.deploy.records import list_installed
from server.deploy.skills import list_skill_targets, resolve_product_skills

PORTAL_SELF_ID = "family_smart_center_web"

DEFAULT_PORTAL_PRODUCTS: list[dict[str, Any]] = [
    {
        "id": "family-smart-apps",
        "title": "智能家庭看板",
        "subtitle": "作业 · 积分 · 心愿 · 时光机",
        "installProductId": "family_smart_apps_web",
        "serviceUrl": "http://{host}:18027/",
    },
    {
        "id": "family-datacenter",
        "title": "智能家庭数据中心",
        "subtitle": "AI 同步写入 · 标准 API · 后台管理",
        "installProductId": "family_smart_datacenter",
        "serviceUrl": "http://{host}:18025/admin",
    },
    {
        "id": "family-mediacenter",
        "title": "智能家庭媒体中心",
        "subtitle": "统一下载与媒体管理",
        "installProductId": "family_mediacenter",
        "serviceUrl": "http://{host}:18026/",
    },
]

DEFAULT_INSTALL_IDS = {item["installProductId"] for item in DEFAULT_PORTAL_PRODUCTS}


def _is_portal_self(product_id: str | None) -> bool:
    return bool(product_id) and product_id == PORTAL_SELF_ID


def _entry(label: str, url: str, *, primary: bool = False, entry_id: str = "") -> dict[str, Any]:
    return {
        "id": entry_id or label,
        "label": label,
        "url": url,
        "primary": primary,
        "enabled": True,
    }


def _card_from_installed(
    record: dict[str, Any],
    *,
    group: str,
    service_url: str = "",
    title: str = "",
    subtitle: str = "",
    card_id: str = "",
) -> dict[str, Any]:
    install_product_id = record.get("productId")
    port = record.get("port")
    entries: list[dict[str, Any]] = []

    if port:
        url = service_url or f"http://{{host}}:{port}/"
        entries.append(_entry("打开服务", url, primary=True, entry_id="service"))

    skills = resolve_product_skills(record)
    skill_block: dict[str, Any] | None = None
    if skills and skills.get("hasSkills"):
        skill_block = {
            "items": skills.get("items") or [],
            "targets": list_skill_targets(skills),
        }

    return {
        "id": card_id or install_product_id,
        "title": title or record.get("title") or install_product_id,
        "subtitle": subtitle or record.get("subtitle") or "",
        "source": "installed",
        "group": group,
        "installed": record.get("installed"),
        "running": record.get("running"),
        "version": record.get("version") or "",
        "installDir": record.get("installDir") or record.get("installDirResolved") or "",
        "installProductId": install_product_id,
        "port": port,
        "notInstalledHint": "",
        "entries": entries,
        "skills": skill_block,
    }


def build_portal_products(root: Path, config_path: Path, example_path: Path) -> list[dict[str, Any]]:
    """Management center cards: only zip-installed products, never the portal itself."""
    del config_path, example_path

    installed = [
        item
        for item in list_installed(root, probe_runtime=False)
        if not _is_portal_self(item.get("productId"))
    ]
    installed_by_id = {item["productId"]: item for item in installed}
    used_install_ids: set[str] = set()
    cards: list[dict[str, Any]] = []

    for spec in DEFAULT_PORTAL_PRODUCTS:
        install_id = spec["installProductId"]
        record = installed_by_id.get(install_id)
        if not record:
            continue
        cards.append(
            _card_from_installed(
                record,
                group="default",
                service_url=spec.get("serviceUrl") or "",
                title=spec["title"],
                subtitle=spec["subtitle"],
                card_id=spec["id"],
            )
        )
        used_install_ids.add(install_id)

    for record in installed:
        product_id = record.get("productId")
        if not product_id or product_id in used_install_ids or product_id in DEFAULT_INSTALL_IDS:
            continue
        cards.append(_card_from_installed(record, group="other"))
        used_install_ids.add(product_id)

    return cards
