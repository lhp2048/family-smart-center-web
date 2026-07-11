from __future__ import annotations

from pathlib import Path

from server.deploy.service_endpoints import (
    build_service_urls,
    normalize_endpoints,
    primary_service_url,
)
from server.deploy.service_registry import build_portal_services, resolve_client_host


def test_resolve_client_host() -> None:
    assert resolve_client_host("192.168.1.10:18024") == "192.168.1.10"
    assert resolve_client_host("[::1]:18024") == "::1"
    assert resolve_client_host(None) == "127.0.0.1"


def test_build_service_urls_datacenter() -> None:
    endpoints = normalize_endpoints(product_id="family_smart_datacenter")
    urls = build_service_urls("http://192.168.1.10:18025", endpoints)
    assert urls["apiBaseUrl"] == "http://192.168.1.10:18025/api/v1"
    assert urls["adminUrl"] == "http://192.168.1.10:18025/admin"
    assert urls["healthUrl"] == "http://192.168.1.10:18025/api/v1/health"
    assert primary_service_url(urls) == "http://192.168.1.10:18025/admin"


def test_build_portal_services_includes_datacenter() -> None:
    root = Path(__file__).resolve().parents[1]
    payload = build_portal_services(root, "192.168.2.11:18024")
    assert payload["portal"]["origin"] == "http://192.168.2.11:18024"
    services = payload["services"]
    assert "datacenter" in services
    dc = services["datacenter"]
    assert dc["port"] == 18025
    assert dc["apiBaseUrl"] == "http://192.168.2.11:18025/api/v1"
    assert dc["productId"] == "family_smart_datacenter"
