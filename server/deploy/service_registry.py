from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from server.deploy.portal_catalog import DEFAULT_PORTAL_PRODUCTS, PORTAL_SELF_ID
from server.deploy.records import list_installed, read_manifest_extras
from server.deploy.service_endpoints import (
    build_service_urls,
    normalize_endpoints,
    primary_service_url,
)
from server.deploy.status import check_ports_parallel, current_portal_port


def resolve_client_host(host_header: str | None) -> str:
    host = (host_header or "127.0.0.1").strip()
    if not host:
        return "127.0.0.1"
    if host.startswith("["):
        end = host.find("]")
        if end > 0:
            return host[1:end]
    if ":" in host:
        return host.rsplit(":", 1)[0] or "127.0.0.1"
    return host


def _portal_version(root: Path) -> str:
    manifest_path = root / "family-product.json"
    if not manifest_path.is_file():
        return ""
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return str(data.get("version") or "")
    except (OSError, json.JSONDecodeError):
        return ""


def _default_port_for_spec(spec: dict[str, Any]) -> int | None:
    service_url = str(spec.get("serviceUrl") or "")
    if ":18027" in service_url:
        return 18027
    if ":18025" in service_url:
        return 18025
    if ":18026" in service_url:
        return 18026
    return None


def _endpoints_for_record(
    install_product_id: str,
    record: dict[str, Any] | None,
    install_dir: Path | None,
) -> dict[str, str]:
    manifest_endpoints: dict[str, Any] | None = None
    package_type = ""
    if install_dir and install_dir.is_dir():
        extras = read_manifest_extras(install_dir)
        package_type = str(extras.get("packageType") or record.get("packageType") or "")
        manifest_path = install_dir / "family-product.json"
        if manifest_path.is_file():
            try:
                raw = json.loads(manifest_path.read_text(encoding="utf-8"))
                endpoints = raw.get("endpoints")
                if isinstance(endpoints, dict):
                    manifest_endpoints = endpoints
                if not package_type:
                    package_type = str(raw.get("packageType") or "")
            except (OSError, json.JSONDecodeError):
                pass
    return normalize_endpoints(
        product_id=install_product_id,
        package_type=package_type,
        manifest_endpoints=manifest_endpoints,
    )


def _build_service_entry(
    *,
    service_id: str,
    install_product_id: str,
    title: str,
    subtitle: str,
    host: str,
    port: int | None,
    endpoints: dict[str, str],
    installed: bool | None,
    running: bool | None,
    version: str = "",
) -> dict[str, Any]:
    origin = f"http://{host}:{port}" if port else ""
    urls = build_service_urls(origin, endpoints) if origin else {
        "origin": "",
        "apiBaseUrl": "",
        "adminUrl": "",
        "healthUrl": "",
        "webUrl": "",
    }
    return {
        "id": service_id,
        "productId": install_product_id,
        "title": title,
        "subtitle": subtitle,
        "version": version,
        "port": port,
        "installed": installed,
        "running": running,
        **urls,
        "primaryUrl": primary_service_url(urls),
    }


def build_portal_services(root: Path, host_header: str | None) -> dict[str, Any]:
    host = resolve_client_host(host_header)
    portal_port = current_portal_port() or 18024
    portal_origin = f"http://{host}:{portal_port}"

    installed = [
        item
        for item in list_installed(root, probe_runtime=False)
        if item.get("productId") != PORTAL_SELF_ID
    ]
    installed_by_id = {item["productId"]: item for item in installed}

    drafts: list[dict[str, Any]] = []
    health_checks: list[tuple[int, str]] = []
    check_keys: list[tuple[int, str] | None] = []
    self_port = current_portal_port()

    for spec in DEFAULT_PORTAL_PRODUCTS:
        install_id = spec["installProductId"]
        record = installed_by_id.get(install_id)
        port = record.get("port") if record else _default_port_for_spec(spec)
        port_int = int(port) if port is not None else None
        install_dir = (
            Path(str(record.get("installDirResolved") or record.get("installDir") or "")).expanduser()
            if record
            else None
        )
        endpoints = _endpoints_for_record(install_id, record, install_dir)
        health_path = endpoints.get("healthPath") or (
            str(record.get("healthPath") or "/") if record else "/"
        )

        installed_flag: bool | None = None if record is None else bool(record.get("installed"))
        running: bool | None
        check_key: tuple[int, str] | None = None
        if port_int and self_port and port_int == self_port:
            running = True
        elif port_int:
            running = None
            check_key = (port_int, health_path)
            health_checks.append(check_key)
        else:
            running = False if record else None

        check_keys.append(check_key)
        drafts.append(
            {
                "service_id": spec.get("discoveryKey") or spec["id"],
                "card_id": spec["id"],
                "install_product_id": install_id,
                "title": spec["title"],
                "subtitle": spec["subtitle"],
                "port_int": port_int,
                "endpoints": endpoints,
                "installed": installed_flag,
                "running": running,
                "version": str(record.get("version") or "") if record else "",
            }
        )

    health_results = check_ports_parallel(health_checks)
    services: dict[str, Any] = {}
    for draft, check_key in zip(drafts, check_keys):
        running = draft["running"]
        if running is None and check_key is not None:
            running = health_results.get(check_key, False)
        entry = _build_service_entry(
            service_id=draft["service_id"],
            install_product_id=draft["install_product_id"],
            title=draft["title"],
            subtitle=draft["subtitle"],
            host=host,
            port=draft["port_int"],
            endpoints=draft["endpoints"],
            installed=draft["installed"],
            running=running,
            version=draft["version"],
        )
        services[draft["service_id"]] = entry

    return {
        "portal": {
            "origin": portal_origin,
            "version": _portal_version(root),
        },
        "services": services,
    }


def get_portal_service(root: Path, host_header: str | None, service_id: str) -> dict[str, Any] | None:
    payload = build_portal_services(root, host_header)
    return payload["services"].get(service_id)
