# Cloudflare 隧道对接 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让门户把已安装服务公布到本机 `family-tunnel`，用 `/tunnel.html` 一个开关完成，并用本地 MCP 调用同一套接口。

**Architecture:** `tunnel_config.py` 按行改 `config-family.yml` 并保存主机名对照。`tunnel_control.py` 结合安装记录、DNS 和 `launchctl`。`main.py` 暴露管理员 API。页面和 MCP 只调这些 API。

**Tech Stack:** FastAPI、现有门户静态页、stdio MCP（`mcp` 可选依赖）、pytest。

## Global Constraints

- 端口只来自安装记录，不手填。
- 关闭只注释 ingress 两行，不删 DNS，不停产品进程。
- 写操作要求 `X-Portal-Admin-Password`。
- 重载只用 macOS `launchctl bootout` 再 `bootstrap`，不用 `kickstart`。
- DNS 不用 `--overwrite-dns`。`already configured` 视为成功。
- 非 macOS 的重载、启动、停止返回 400。
- 页面是 `/tunnel.html`，一行一个开关，不放重载和启停按钮。
- MCP 不直接改 yml，也不调用 `launchctl`。

---

### Task 1: YAML 与主机名

**Files:**
- Create: `server/deploy/tunnel_config.py`
- Test: `tests/test_tunnel_config.py`

- [ ] 注释与取消注释、插在 404 之前、不改无关规则、拒绝非法主机名
- [ ] `pytest tests/test_tunnel_config.py -v` 通过

### Task 2: 开关、DNS、launchctl

**Files:**
- Create: `server/deploy/tunnel_control.py`
- Modify: `server/main.py`
- Modify: `.env.example`
- Test: `tests/test_tunnel_control.py`

- [ ] enable 写 yml、调用 route dns、bootout 再 bootstrap
- [ ] disable 只注释并重载
- [ ] DNS 失败仍 `ok` 且带 `dnsWarning`
- [ ] 非 darwin 的 reload 返回 400
- [ ] `pytest tests/test_tunnel_control.py tests/test_tunnel_config.py -v` 通过

### Task 3: 设置页

**Files:**
- Create: `public/tunnel.html`
- Create: `public/js/tunnel.js`
- Modify: `public/index.html`
- Modify: `public/css/console.css`

- [ ] 与主页同一顶栏；每行子域名加开关
- [ ] 门户设置页有入口

### Task 4: MCP

**Files:**
- Create: `mcp_server/server.py`

- [ ] 工具只请求本机门户 API
