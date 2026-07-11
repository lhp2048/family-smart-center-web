from __future__ import annotations

from pathlib import Path
from typing import Any

from server.deploy.portal_catalog import (
    DEFAULT_INSTALL_IDS,
    DEFAULT_PORTAL_PRODUCTS,
    PORTAL_SELF_ID,
)
from server.deploy.records import list_installed
from server.deploy.service_registry import build_portal_services
from server.deploy.skills import list_skill_targets, resolve_product_skills

DEFAULT_INSTALL_IDS = DEFAULT_INSTALL_IDS
PORTAL_SELF_ID = PORTAL_SELF_ID
DEFAULT_PORTAL_PRODUCTS = DEFAULT_PORTAL_PRODUCTS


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


def build_portal_products(
    root: Path,
    config_path: Path,
    example_path: Path,
    *,
    host_header: str | None = None,
) -> list[dict[str, Any]]:
    """Management center cards: only zip-installed products, never the portal itself."""
    del config_path, example_path

    services_payload = build_portal_services(root, host_header)
    services_by_id = services_payload.get("services") or {}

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
        service = services_by_id.get(spec["id"]) or {}
        service_url = service.get("primaryUrl") or spec.get("serviceUrl") or ""
        if service_url and "{host}" in service_url:
            host = services_payload["portal"]["origin"].split("://", 1)[-1]
            if ":" in host:
                host = host.rsplit(":", 1)[0]
            service_url = service_url.replace("{host}", host)
        cards.append(
            _card_from_installed(
                record,
                group="default",
                service_url=service_url,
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
