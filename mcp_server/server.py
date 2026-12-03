#!/usr/bin/env python3
"""本地 MCP：转调本机门户的隧道接口，不直接改配置文件。"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("family-smart-center")


def _base() -> str:
    port = os.environ.get("PORT", "18024").strip() or "18024"
    return f"http://127.0.0.1:{port}"


def _request(method: str, path: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    headers["X-Portal-Admin-Password"] = os.environ.get("PORTAL_ADMIN_PASSWORD", "admin")
    request = urllib.request.Request(
        f"{_base()}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(detail)
            detail = str(parsed.get("detail") or parsed.get("error") or detail)
        except json.JSONDecodeError:
            pass
        raise RuntimeError(detail) from exc
    if not raw:
        return {}
    return json.loads(raw)


def _with_config(body: dict, config_path: str) -> dict:
    if config_path.strip():
        body["configPath"] = config_path.strip()
    return body


@mcp.tool()
def list_tunnel_services(config_path: str = "") -> str:
    """列出本机隧道配置，以及选中配置上已安装服务的主机名和是否已公布。"""
    query = f"?config={urllib.parse.quote(config_path)}" if config_path.strip() else ""
    return json.dumps(_request("GET", f"/api/v1/tunnel/services{query}"), ensure_ascii=False)


@mcp.tool()
def create_tunnel(name: str) -> str:
    """新建一条 Cloudflare 隧道、本地配置和独立的 LaunchAgent，不改动正在运行的其他隧道。"""
    return json.dumps(_request("POST", "/api/v1/tunnel/tunnels", {"name": name}), ensure_ascii=False)


@mcp.tool()
def set_service_hostname(product_id: str, hostname: str, config_path: str = "") -> str:
    """为已安装服务设置公网主机名。若当前已公布，会改所选隧道配置并重新加载。"""
    payload = _request(
        "PUT",
        f"/api/v1/tunnel/services/{product_id}/hostname",
        _with_config({"hostname": hostname}, config_path),
    )
    return json.dumps(payload, ensure_ascii=False)


@mcp.tool()
def enable_service(product_id: str, hostname: str = "", config_path: str = "") -> str:
    """按产品打开所选隧道上的公网转发。hostname 为空时使用已保存的主机名。"""
    body = {"hostname": hostname} if hostname.strip() else {}
    return json.dumps(
        _request("POST", f"/api/v1/tunnel/services/{product_id}/enable", _with_config(body, config_path)),
        ensure_ascii=False,
    )


@mcp.tool()
def disable_service(product_id: str, config_path: str = "") -> str:
    """关闭该服务在所选隧道上的公网转发。不删除 DNS，也不停止本机服务。"""
    return json.dumps(
        _request("POST", f"/api/v1/tunnel/services/{product_id}/disable", _with_config({}, config_path)),
        ensure_ascii=False,
    )


@mcp.tool()
def tunnel_status(config_path: str = "") -> str:
    """查看所选 cloudflared 配置对应的连接器是否在跑。"""
    query = f"?config={urllib.parse.quote(config_path)}" if config_path.strip() else ""
    return json.dumps(_request("GET", f"/api/v1/tunnel/status{query}"), ensure_ascii=False)


@mcp.tool()
def reload_tunnel(config_path: str = "") -> str:
    """重新加载所选隧道的 cloudflared。"""
    return json.dumps(
        _request("POST", "/api/v1/tunnel/connector/reload", _with_config({}, config_path)),
        ensure_ascii=False,
    )


@mcp.tool()
def start_tunnel(config_path: str = "") -> str:
    """启动所选隧道的 LaunchAgent。"""
    return json.dumps(
        _request("POST", "/api/v1/tunnel/connector/start", _with_config({}, config_path)),
        ensure_ascii=False,
    )


@mcp.tool()
def stop_tunnel(config_path: str = "") -> str:
    """卸掉所选隧道的 LaunchAgent。"""
    return json.dumps(
        _request("POST", "/api/v1/tunnel/connector/stop", _with_config({}, config_path)),
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run()
