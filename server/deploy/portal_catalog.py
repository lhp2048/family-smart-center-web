from __future__ import annotations

from typing import Any

PORTAL_SELF_ID = "family_smart_center_web"

DEFAULT_PORTAL_PRODUCTS: list[dict[str, Any]] = [
    {
        "id": "family-smart-apps",
        "discoveryKey": "smart-apps",
        "title": "智能家庭看板",
        "subtitle": "作业 · 积分 · 心愿 · 时光机",
        "installProductId": "family_smart_apps_web",
        "serviceUrl": "http://{host}:18027/",
    },
    {
        "id": "family-datacenter",
        "discoveryKey": "datacenter",
        "title": "智能家庭数据中心",
        "subtitle": "AI 同步写入 · 标准 API · 后台管理",
        "installProductId": "family_smart_datacenter",
        "serviceUrl": "http://{host}:18025/admin",
    },
    {
        "id": "family-mediacenter",
        "discoveryKey": "mediacenter",
        "title": "智能家庭媒体中心",
        "subtitle": "统一下载与媒体管理",
        "installProductId": "family_mediacenter",
        "serviceUrl": "http://{host}:18026/",
    },
]

DEFAULT_INSTALL_IDS = {item["installProductId"] for item in DEFAULT_PORTAL_PRODUCTS}

SERVICE_ID_BY_INSTALL: dict[str, str] = {
    item["installProductId"]: item["id"] for item in DEFAULT_PORTAL_PRODUCTS
}
