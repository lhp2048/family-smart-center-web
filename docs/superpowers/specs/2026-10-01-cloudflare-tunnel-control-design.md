# 已安装服务对接 Cloudflare 隧道

**日期：** 2026-10-01  
**范围：** `family-smart-center-web` 增加隧道配置 API、主控台「隧道」页、本地 MCP

## 目标

在跑着门户和 `cloudflared` 的那台机器上，把**已安装服务**公布到选中的那条隧道。独立设置页 `/tunnel.html` 先选择或新建隧道，再改子域名、打开或关闭某条公网转发。本地 MCP 调用同一套接口。

打开一个服务时：按安装记录里的端口写入**当前选中的那份配置**，必要时绑定 DNS，然后只重新加载这份配置对应的 LaunchAgent。关闭时只注释这条转发并重新加载。域名和 DNS 保留，本机服务进程不停。外网再访问该域名得到隧道的 404。

## 已确认决策

| 项 | 选择 |
|----|------|
| 形态 | 做在门户里，不另做可安装服务 |
| 执行 | 门户管理员 API 改配置并重载隧道；MCP 只转调本机 `127.0.0.1:18024` |
| 页面 | 独立设置页 `/tunnel.html`，不进主控台导航 |
| 对象 | `~/.mxonepeer/services/` 里的已安装服务 |
| 端口 | 只用安装记录中的端口，不在隧道页手填 |
| 关闭 | 注释 ingress 两条规则，不删 DNS，不停产品进程 |
| 鉴权 | 写操作要求 `X-Portal-Admin-Password`，与安装升级相同 |
| 重载 | macOS 使用 `launchctl bootout` 再 `bootstrap`。不用 `kickstart`（本机 `gui` 域返回 125） |

## 配置

`~/.cloudflared` 里每一份非 SSH 的 yml / yaml 都是一条可选隧道，名字取文件里的 `tunnel:`。同一条 Cloudflare 隧道如果有多份配置，按文件分开列出。只含 `ssh://` 的配置不出现。正在运行的标为运行中。

未指定配置时，默认选中：

1. 环境变量 `CLOUDFLARED_CONFIG`（只有要强制指定时才设置）
2. 正在运行的非 SSH `cloudflared --config`
3. `~/Library/LaunchAgents/com.cloudflare.cloudflared.plist` 里的 `--config`
4. `~/.cloudflared/config.yml`

接口可以通过 `config` 查询参数或正文里的 `configPath` 改选。路径必须落在 `~/.cloudflared` 内。重载、启动、停止只作用于指向这份配置的 LaunchAgent，不碰其他隧道。

新建隧道：`POST /api/v1/tunnel/tunnels`，正文 `{"name":"photos"}`。名称只能是字母、数字、连字符和下划线。执行 `cloudflared tunnel create`，写入 `~/.cloudflared/config-<名称>.yml`（`tunnel:`、`credentials-file`、最后的 `http_status:404`），并新增 `~/Library/LaunchAgents/com.cloudflare.cloudflared.<名称>.plist`，然后 `bootstrap` 这一条。不修改已经在跑的其他配置和启动项。启动失败时配置仍保留，响应带 `startWarning`。

不另存对照表。页面和接口直接解析选中的那份配置：用 `http://localhost:{端口}` 或 `http://127.0.0.1:{端口}` 对上安装记录里的端口。注释掉的规则仍然读出主机名，但显示为未公布。对不上任何已安装端口的规则保持原样，不在页面上改。

ingress 运行形态：

```yaml
  - hostname: datacenter.mx1024.com
    service: http://localhost:18025
```

关闭时这两行都加上 `# ` 前缀。最后一条必须保持：

```yaml
  - service: http_status:404
```

新规则插在这条之前。`service` 固定为 `http://localhost:{安装记录端口}`。

## API

读写接口都需要管理员密码，请求头 `X-Portal-Admin-Password`。失败返回 403。打开 `/tunnel.html` 时先校验已保存的密码；不正确则不加载列表，并提示去门户设置保存密码。

`GET /api/v1/tunnel/services`

```json
{
  "ok": true,
  "data": {
    "tunnelName": "family-tunnel",
    "configPath": "/Users/mx/.cloudflared/config.yml",
    "connectorRunning": true,
    "tunnels": [
      {
        "name": "family-tunnel",
        "configPath": "/Users/mx/.cloudflared/config.yml",
        "fileName": "config.yml",
        "running": true,
        "label": "com.cloudflare.cloudflared"
      }
    ],
    "services": [
      {
        "productId": "family_smart_datacenter",
        "title": "智能家庭数据中心",
        "port": 18025,
        "running": true,
        "hostname": "datacenter.mx1024.com",
        "published": true,
        "publicUrl": "https://datacenter.mx1024.com/"
      }
    ]
  }
}
```

未设置主机名时 `hostname` 为空字符串，`published` 为 false，`publicUrl` 为空。查询参数 `config` 指定要查看的配置文件；不传时用上面的默认选中项。

`POST /api/v1/tunnel/tunnels`  
正文：`{"name":"photos"}`。新建隧道、配置文件和独立 LaunchAgent。

`PUT /api/v1/tunnel/services/{productId}/hostname`  
正文：`{"hostname":"photo.mx1024.com","configPath":"/Users/mx/.cloudflared/config.yml"}`。`configPath` 可省略，省略时用默认选中的配置。  
主机名必须是单个 FQDN，不能带协议、端口、路径。服务必须已安装。改的是该端口在 yml 里的那条规则。若当前已公布，改完后重载隧道。若尚未公布，写成注释规则，不重载。

`POST /api/v1/tunnel/services/{productId}/enable`  
正文可带 `{"hostname":"photo.mx1024.com","configPath":"..."}`。带了主机名就用这个；没带则用该端口在所选 yml 里已有的主机名。没有主机名或端口时返回 400。取消注释或新增 ingress，执行 `cloudflared tunnel route dns <隧道名> <主机名>`，再重载**这一份配置对应的** LaunchAgent。DNS 已指向该隧道（命令返回 already configured）视为成功。DNS 失败时 ingress 仍保存，响应 `ok: true` 且带 `dnsWarning`，不使用 `--overwrite-dns`。

`POST /api/v1/tunnel/services/{productId}/disable`  
注释该主机名的两条规则并重载。不删除 DNS，不停止该服务进程。

`GET /api/v1/tunnel/status`  
`connectorRunning`：本机是否有 `cloudflared` 进程带上这次发现的那份配置路径。`configPath` 是实际读到的文件。

`POST /api/v1/tunnel/connector/reload`  
`bootout` 后 `bootstrap`。

`POST /api/v1/tunnel/connector/stop`  
只做 `bootout`。卸掉之后 `KeepAlive` 不会再拉起。

`POST /api/v1/tunnel/connector/start`  
`bootstrap` 该 plist。

非 macOS 调用重载、启动、停止时返回 400，说明当前只支持这台 Mac 上的 launchd。

## 页面

单独的设置页 `/tunnel.html`。外观与主页同一套：`console-app` 顶栏、浅色底、`portal.css` 与 `console.css`。顶栏三个入口链回 `/#overview`、`/#deploy`、`/#settings`，当前页不放进这三项导航，也不占用 `/#tunnel`。

现有「门户设置」面板只增加一个入口链到 `/tunnel.html`。宣传页不放这条入口。

页面上方先选择一条隧道，或填写名称后新建。选中之后，下面才是已安装服务。服务区仍然是一行一个开关，没有「保存域名」「打开」「关闭」「重载」多步按钮。整页也不放停止隧道、启动隧道。重载、启停仍留给 API 和 MCP，并且只作用于当前选中的那条。

每一行是一个已安装服务：

- 名称、端口、本机是否在听。
- 一个子域名输入框。
- 一个开关。打开时把输入框里的域名交给 enable（同时写入、绑定 DNS、重载）。关闭时调用 disable。
- 已公布时，名称旁是 `https://主机名/` 链接。
- 操作进行中开关不可再点。失败时用主页同款 toast，并把开关拨回原位。

未安装的服务不出现。没有端口时开关不可用。密码沿用 `token.js` 的 `authHeaders`（sessionStorage，缺省 `admin`）。

涉及文件：新建 `public/tunnel.html`、`public/js/tunnel.js`；`public/index.html` 的设置面板只加链接。`router.js` 与 `console.js` 的面板列表不改。

## Skill

WorkBuddy 和 Cursor 用 Skill，不把 MCP 当作安装入口。技能在 `skills/family-smart-center/SKILL.md`，只调用本机门户的隧道接口。

`product.json` 声明该技能。总览里已安装的门户会出现「安装到 WorkBuddy」和「安装到 Cursor」，分别执行：

- `scripts/install-workbuddy-skill.sh` → `~/.workbuddy/skills/family-smart-center/`
- `scripts/install-skill.sh --user` → `~/.cursor/skills/family-smart-center/`

安装后重启对应客户端。

## MCP

`mcp_server/server.py` 仍可给 Cursor 当本地 MCP，stdio，名称 `family-smart-center`。只请求 `http://127.0.0.1:${PORT:-18024}`。写操作带环境变量 `PORTAL_ADMIN_PASSWORD`。它不在总览的一键安装里。

工具：

| 工具 | 作用 |
|------|------|
| `list_tunnel_services` | 本机隧道配置，以及选中配置上的已安装服务。可传 `config_path` |
| `create_tunnel` | 新建隧道、配置文件和独立 LaunchAgent |
| `set_service_hostname` | `product_id`，`hostname` |
| `enable_service` | 按产品打开公网转发 |
| `disable_service` | 关闭公网转发 |
| `reload_tunnel` | 重新加载 cloudflared |
| `tunnel_status` | 连接器是否在跑 |
| `start_tunnel` / `stop_tunnel` | 启动或卸掉 launchd 服务 |

Cursor 在**同一台机器**上配置，例如：

```json
{
  "mcpServers": {
    "family-smart-center": {
      "command": "python",
      "args": ["/Users/mx/family_smart_center_web/mcp_server/server.py"],
      "env": {
        "PORTAL_ADMIN_PASSWORD": "admin",
        "PORT": "18024"
      }
    }
  }
}
```

MCP 不直接改 yml，也不调用 `launchctl`。

## 错误

- 产品未安装：400
- 打开时没有主机名或端口：400
- 主机名格式不对：400
- 找不到配置文件或 plist：500，并带路径
- `launchctl` 失败：502，正文包含命令输出。yml 保持本次已经写入的内容，可再调用 reload

## 测试

用临时目录里的 yml 做单元测试：按端口读出已有规则、插入规则在 404 之前、注释与取消注释、不改动无关规则、非法主机名被拒绝。不要求本机真的有 `cloudflared` 或 launchd。命令执行通过可替换的 runner 注入。

## 非目标

- 不把隧道迁到 Cloudflare 控制面板
- 不管理 `macmini-ssh` 或 SSH 主机名
- 不手写任意端口，不覆盖已有 DNS 记录
- 不改总览里现有的 `http://主机:端口` 局域网地址
- 不做 Windows / Linux 的隧道进程管理
