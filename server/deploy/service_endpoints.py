from __future__ import annotations

from typing import Any

DEFAULT_ENDPOINTS: dict[str, dict[str, str]] = {
    "static-web": {
        "webPath": "/",
        "healthPath": "/",
    },
    "python-service": {
        "apiBasePath": "/api/v1",
        "adminPath": "/admin",
        "healthPath": "/api/v1/health",
        "webPath": "/",
    },
    "mediacenter": {
        "apiBasePath": "/api/v1",
        "healthPath": "/health",
        "webPath": "/",
    },
}

PRODUCT_ENDPOINT_OVERRIDES: dict[str, dict[str, str]] = {
    "family_smart_datacenter": {
        "apiBasePath": "/api/v1",
        "adminPath": "/admin",
        "healthPath": "/api/v1/health",
        "webPath": "/",
    },
    "family_mediacenter": {
        "apiBasePath": "/api/v1",
        "healthPath": "/health",
        "webPath": "/",
    },
    "family_smart_apps_web": {
        "webPath": "/",
        "healthPath": "/",
    },
    "family_game_box": {
        "apiBasePath": "/api/v1",
        "healthPath": "/api/v1/health",
        "webPath": "/",
    },
    "family_guard": {
        "apiBasePath": "/api/v1",
        "adminPath": "/admin",
        "healthPath": "/api/v1/health",
        "webPath": "/admin",
    },
}


def normalize_endpoints(
    *,
    product_id: str = "",
    package_type: str = "",
    manifest_endpoints: dict[str, Any] | None = None,
) -> dict[str, str]:
    merged: dict[str, str] = {}
    if package_type and package_type in DEFAULT_ENDPOINTS:
        merged.update(DEFAULT_ENDPOINTS[package_type])
    if product_id in PRODUCT_ENDPOINT_OVERRIDES:
        merged.update(PRODUCT_ENDPOINT_OVERRIDES[product_id])
    if isinstance(manifest_endpoints, dict):
        for key, value in manifest_endpoints.items():
            if value is None:
                continue
            text = str(value).strip()
            if text:
                merged[str(key)] = text if text.startswith("/") else f"/{text}"
    return merged


def _join_origin_path(origin: str, path: str) -> str:
    base = origin.rstrip("/")
    if not path:
        return base
    suffix = path if path.startswith("/") else f"/{path}"
    return f"{base}{suffix}"


def build_service_urls(origin: str, endpoints: dict[str, str]) -> dict[str, str]:
    api_base_path = endpoints.get("apiBasePath") or ""
    admin_path = endpoints.get("adminPath") or ""
    health_path = endpoints.get("healthPath") or "/"
    web_path = endpoints.get("webPath") or "/"
    return {
        "origin": origin,
        "apiBaseUrl": _join_origin_path(origin, api_base_path) if api_base_path else "",
        "adminUrl": _join_origin_path(origin, admin_path) if admin_path else "",
        "healthUrl": _join_origin_path(origin, health_path),
        "webUrl": _join_origin_path(origin, web_path),
    }


def primary_service_url(urls: dict[str, str]) -> str:
    if urls.get("adminUrl"):
        return urls["adminUrl"]
    if urls.get("webUrl"):
        return urls["webUrl"]
    if urls.get("apiBaseUrl"):
        return urls["apiBaseUrl"]
    return urls.get("origin") or ""
