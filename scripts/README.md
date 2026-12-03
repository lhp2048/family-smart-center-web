# family_smart_center_web — scripts 操作说明

日常开发与打包**统一在本目录执行**。项目根目录的 `start.bat` / `start.sh` 仅为快捷入口，内部会转调 `scripts/dev.*`。

在 `family_smart_center_web` 目录下执行：

```bat
scripts\dev.bat
```

```bash
./scripts/dev.sh
```

> **Windows 注意**：`.bat` 脚本使用 **纯 ASCII** 编写，避免 cmd 因 UTF-8 中文乱码导致命令被截断。说明文字见本 README（中文）与各脚本内英文 `rem`。

---

## REQ 脚本对照（根目录 REQ.txt §开发/打包/安装部署）

| REQ 条目 | 脚本 | 说明 |
|----------|------|------|
| 开发 `dev.bat/sh` | `dev.bat` / `dev.sh` | 本地热重载，读 `public/` |
| 编译 `build.*` | `build.bat` / `build.sh` | 组装 `dist/` |
| 打包 `pack.*` | `pack.bat` / `pack.sh` | 打 zip + 写索引 |
| 编译打包 `build_and_pack.*` | `build.bat` + `pack.*` | Win / Linux |
| 安装 `install.bat/sh` | `deploy/install.*` → zip 根目录 | 内部调用 `service.* install` |
| 维护 `service.bat/sh` | `deploy/service.*` → zip 根目录 | **单脚本 + 参数**：install/start/stop/restart/status/uninstall |
| WorkBuddy skill | `install-workbuddy-skill.sh` / `.bat` | 装到 `~/.workbuddy/skills/family-smart-center` |
| 通用 skill | `install-skill.sh` / `.bat` | 装到 `~/.cursor/skills/family-smart-center` |
| manifest | `product.json` | 见 `docs/FAMILY_PACKAGING.md` |

---

## MXOnePeer / 门户安装包约定

同一份 zip 同时给 Family Smart 门户与 MXOnePeer 节点使用。打包与维护脚本需对齐：

- Zip 成员路径仅用 `/`，禁止 `..`、绝对路径、盘符、`\`、符号链接；打包走 `make_zip.py`（`pack.bat` / `pack.sh` 统一调用）。
- Unix 调用：`sh service.sh <action>`（不用 `bash`）；门户/MXOnePeer **不传** `--port` / `--force`。
- Windows：`service.bat <action>`（仅取第一个参数）。
- 动作：`install` · `start` · `stop` · `restart` · `status` · `uninstall`。
- `product.json` 的 `platforms.<系统>.serviceScript` 必须在产物中存在；`validate_manifest.py --dist` 会校验当前系统对应脚本。

设计说明：[`../docs/superpowers/specs/2026-12-02-mxonepeer-packaging-design.md`](../docs/superpowers/specs/2026-12-02-mxonepeer-packaging-design.md)

---

## 脚本一览

| 脚本 | 平台 | 用途 |
|------|------|------|
| `setup_venv.bat` / `setup_venv.sh` | Win / Mac·Linux | 创建 `.venv`（**自动选 Python 3.10+**，优先 3.13→3.12→3.11→3.10） |
| **`dev.bat` / `dev.sh`** | Win / Mac·Linux | **本地开发（推荐）**：热重载、读 `public/` + `server/`、`:18024` |
| `build.bat` / `build.sh` | Win / Mac·Linux | 组装 `dist/`（含 zip 根目录 install/start/stop/restart） |
| `serve.bat` / `serve.sh` | Win / Mac·Linux | 以 `dist/` 运行（模拟打包产物，无热重载） |
| `pack.bat` / `pack.sh` | Win / Mac·Linux | **先 build 再打 zip**（避免把过期 dist 打进包），写 `dist_out/package-index.json` |
| `build_and_pack.bat` / `.sh` | Win / Linux·Mac | 等同 `pack.*` |
| `stop.bat` | Windows | 开发时强制释放 `:18024` |
| `validate_manifest.py` | 跨平台 | 校验 `product.json`（可选 `--dist`） |
| `write_package_info.py` | 跨平台 | 打包后写入 `dist_out/*.package.json` |
| `read_manifest_field.py` | 跨平台 | 从 manifest 读字段（供 `pack.bat` 内部使用） |

**解压 zip 后**（安装目录根路径）：

| 脚本 | 用途 |
|------|------|
| `install.bat` / `install.sh` | 安装入口（等同 `service.* install`） |
| `service.bat` / `service.sh` | 统一维护：`install` · `start` · `stop` · `restart` · `status` · `uninstall` |

示例：

```bat
service.bat install
service.bat restart
```

```bash
sh service.sh install
sh service.sh restart
```

门户与 MXOnePeer 只传动作名；需要强制重启时由 `service.sh` 内部处理，调用方不要加 `--force`。

---

## 常用流程

### 1. 本地开发（改 UI / 后端）

```bat
scripts\dev.bat
```

- 自动 `setup_venv`（若无 `.venv`）
- 释放 `:18024` 端口
- 静态资源来自 **`public/`**（不是 `dist/`）
- 浏览器：`http://127.0.0.1:18024`

### 2. 验证打包产物

```bat
scripts\build.bat
scripts\serve.bat
```

修改 `public/` 后须先 **`build.bat`** 再 `serve.bat`。

### 3. 打门户 zip（发布 / 自升级）

```bat
scripts\pack.bat
```

或 `scripts\build_and_pack.bat`（内部同样会先 build）。产物：`dist_out/family_smart_center_web.zip`。上传到 Mac「安装升级」前请确认用的是这次刚打出的 zip。

### 4. 模拟解压安装

```bat
scripts\build.bat
cd dist
service.bat install
```

或 Linux/macOS：`./service.sh install`

---

## 环境变量

| 变量 / 文件 | 说明 |
|-------------|------|
| `.env` | **推荐** 安装目录配置文件；首次 `install` 从 `.env.example` 生成，启动时自动加载 |
| `PORTAL_ADMIN_PASSWORD` | 管理员密码（`.env` 中默认 `admin`） |
| `PORT` | 监听端口，默认 `18024` |
| `HOST` | 绑定地址；`dev` 默认 `127.0.0.1`，`serve` 默认 `0.0.0.0` |
| `PORTAL_DEV` | `dev.*` 自动设为 `1`（禁用静态资源缓存） |
| `PYTHON_BIN` | 指定创建 venv 的 Python，如 `python3.12`（需 >= 3.10） |

---

## 相关文档

- 项目说明：[`../README.md`](../README.md)
- 需求与 API：[`../REQ.txt`](../REQ.txt)
- MXOnePeer 对齐设计：[`../docs/superpowers/specs/2026-12-02-mxonepeer-packaging-design.md`](../docs/superpowers/specs/2026-12-02-mxonepeer-packaging-design.md)
- 打包规范：[`../../docs/FAMILY_PACKAGING.md`](../../docs/FAMILY_PACKAGING.md)
- 解压部署：[`../deploy/INSTALL.txt`](../deploy/INSTALL.txt)
