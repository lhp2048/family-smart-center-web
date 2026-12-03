# family_smart_center_web



家庭智能中心 **Web 门户**（:18024）：产品宣传、管理入口、全局配置、**从 zip 安装/升级其他 Family 服务**。



与 [`family_smart_apps`](../family_smart_apps/) **独立部署**；Flutter App 及 Web 看板（:18027）单独构建，门户通过链接或「安装升级」页部署。



**日常操作请使用 [`scripts/`](scripts/README.md) 下脚本**（根目录 `start.bat` / `start.sh` 仅为快捷入口）。



## 端口与职责



| 路径/服务 | 说明 |

|-----------|------|

| `/` · `/#overview` | **主控台**（服务总览；`defaultHome=marketing` 时无 hash 则跳宣传页） |

| `/marketing.html` | 产品宣传 |

| `/#deploy` · `/deploy.html` | 安装升级（并入主控台；旧 URL 重定向） |

| `/#settings` · `/settings.html` | 门户设置（并入主控台；旧 URL 重定向） |

| `/portal.html` | 重定向到 `/#overview` |

| `GET /api/v1/portal/products` | 管理入口（内置三产品 + 其他已安装） |

| `GET/PUT /api/portal-config` | 读写 `site-config.json`（仅 defaultHome） |

| `POST /api/v1/deploy/analyze` · `apply` | 解析 zip、安装/升级 |



## 快速开始



**本地开发（推荐）**



```bat

cd family_smart_center_web

scripts\dev.bat

```



```bash

cd family_smart_center_web

./scripts/dev.sh

```



- 自动创建 `.venv`、安装依赖、释放 `:18024`

- 直接读取 **`public/`**、**`server/`**，无需先 build

- 浏览器：`http://127.0.0.1:18024`



**模拟打包产物（dist/）**



```bat

scripts\setup_venv.bat

scripts\build.bat

scripts\serve.bat

```



Mac/Linux：`./scripts/setup_venv.sh` → `./scripts/build.sh` → `./scripts/serve.sh`



> 修改 `public/` 后若用 `serve.*`，须先执行 `scripts/build.*` 同步到 `dist/`。



**打 zip 发布**



```bat

scripts\build_and_pack.bat

```



脚本说明详见 [`scripts/README.md`](scripts/README.md)。



## 安装/升级 zip（通用）



1. 各服务 zip **根目录**须含 **`product.json`**

2. 打开 **安装升级** → 上传 zip 或填服务器本地路径 → **解析安装包**

3. 门户对比 `~/.mxonepeer/services/<id>.json`（可用 `MXONEPEER_SERVICES_DIR` 覆盖），提示 **安装** 或 **升级**

4. 确认后解压并写入安装记录；**管理入口**与**设置页**按安装状态展示



App Web zip：`family_smart_apps\scripts\build_and_pack.bat`



写操作需 `PORTAL_ADMIN_PASSWORD`（未设置时默认为 `admin`）。可在安装目录 `.env` 中配置，服务启动时自动加载。



## 打包发布 Mac

**在 Windows 上打 zip（推荐，部署到 Win / Linux / macOS）：**

```bat
cd family_smart_center_web
scripts\build_and_pack.bat
```

产物：`dist_out/family_smart_center_web.zip`，解压后见 **`INSTALL.txt`**（三端说明）。

| 平台 | 统一维护脚本 | 说明 |
|------|--------------|------|
| **Windows** | `service.bat install\|start\|stop\|restart\|status\|uninstall` | 单脚本 + 参数 |
| **Linux / macOS** | `./service.sh install\|start\|stop\|restart\|status\|uninstall` | 同上 |

快捷安装：`install.bat` / `./install.sh`（内部调用 `service.* install`）。

**Mac/Linux 上也可打包：**

```bash
chmod +x scripts/build_and_pack.sh
./scripts/build_and_pack.sh
```



## 配置



- 门户设置：`site-config.json` 仅含 `defaultHome`（模板 `site-config.example.json`）

- 安装包清单：各 zip 内 `product.json`（模板 `product.template.json`）

- 打包规范：[`docs/FAMILY_PACKAGING.md`](../docs/FAMILY_PACKAGING.md)

- 安装记录：`~/.mxonepeer/services/<productId>.json`（运行时；`MXONEPEER_SERVICES_DIR` 可覆盖）


