---
name: family-smart-center
description: 在跑着家庭智能中心门户的这台 Mac 上，选择或新建 Cloudflare 隧道，并把已安装服务公布到公网域名。
version: 1.0.0
author: family-smart-center
tags: [cloudflare, tunnel, 隧道, 域名, 门户]
trigger_keywords: [隧道, cloudflare, 公网, 域名, 公布, cloudflared]
---

# 家庭智能中心 · 隧道

通过本机门户接口管理 Cloudflare 隧道。只改选中的那份本地配置，并只重载它对应的 LaunchAgent。不直接改 yml，也不自己调用 `launchctl`。

## 前置条件

1. 门户已在这台机器上运行，默认 `http://127.0.0.1:18024`。
2. 读和写都要带请求头 `X-Portal-Admin-Password`。密码与门户「设置」里的管理员密码相同。安装后若没改过，默认是 `admin`。
3. SSH 隧道不在列表里，也不要去改它。

先确认门户在听：

```bash
curl -sS -H "X-Portal-Admin-Password: <管理员密码>" http://127.0.0.1:18024/api/v1/tunnel/services
```

## 工作流程

1. 列出本机隧道和已安装服务。
2. 没有想用的隧道时，先新建。
3. 之后的打开、关闭、改域名都带上选中配置的 `configPath`。
4. 打开时带上主机名。DNS 绑定失败时响应里有 `dnsWarning`，转发规则仍然已经写入。

## 列出隧道

```http
GET /api/v1/tunnel/services
X-Portal-Admin-Password: <管理员密码>
```

`data.tunnels` 每一项有 `name`、`configPath`、`fileName`、`running`。同一条 Cloudflare 隧道若有多份配置，按文件分开选。`data.services` 是已安装服务在当前配置上的主机名和是否已公布。

指定某一份配置：

```http
GET /api/v1/tunnel/services?config=/Users/mx/.cloudflared/config-family.yml
```

## 新建隧道

```http
POST /api/v1/tunnel/tunnels
X-Portal-Admin-Password: <管理员密码>
Content-Type: application/json

{"name":"photos"}
```

名称只能是字母、数字、连字符和下划线。这会新建一条隧道、一份 `config-<名称>.yml` 和一个独立的 LaunchAgent，不改正在跑的其他隧道。启动失败时看 `startWarning`。

## 打开或关闭某个服务

`productId` 用列表里的值，例如 `family_photos`。

打开：

```http
POST /api/v1/tunnel/services/family_photos/enable
X-Portal-Admin-Password: <管理员密码>
Content-Type: application/json

{
  "hostname": "photo.mx1024.com",
  "configPath": "/Users/mx/.cloudflared/config-photos.yml"
}
```

关闭（不删 DNS，也不停本机服务）：

```http
POST /api/v1/tunnel/services/family_photos/disable
X-Portal-Admin-Password: <管理员密码>
Content-Type: application/json

{"configPath": "/Users/mx/.cloudflared/config-photos.yml"}
```

只改主机名、暂不公布：

```http
PUT /api/v1/tunnel/services/family_photos/hostname
X-Portal-Admin-Password: <管理员密码>
Content-Type: application/json

{
  "hostname": "photo.mx1024.com",
  "configPath": "/Users/mx/.cloudflared/config-photos.yml"
}
```

主机名必须是域名，不能带协议、端口或路径。

## 整条隧道

这些接口同样要带管理员密码，正文可带 `configPath`。省略时用当前默认选中的那份配置。

| 动作 | 请求 |
|------|------|
| 是否在跑 | `GET /api/v1/tunnel/status?config=<配置路径>` |
| 重新加载 | `POST /api/v1/tunnel/connector/reload` |
| 启动 | `POST /api/v1/tunnel/connector/start` |
| 停止 | `POST /api/v1/tunnel/connector/stop` |
