# MXOnePeer 安装包方案对齐设计

日期：2026-12-02  
范围：`family-smart-center-web` 打包脚本 + 安装升级（门户部署内核）  
参照：`/Users/muxin/Desktop/working/MXOnePeer/packaging/安装包说明.md`  
决策：全对齐节点语义（方案 A / 实现路径 1）

## 目标

同一份 zip 可被 Family Smart 门户与 MXOnePeer 节点安装/更新。门户的打包产出与安装升级行为与《安装包说明》一致。

## 非目标

- 不改产品中心营销页、隧道控制、管理员密码流程。
- 本次不改其他产品仓库的打包脚本；其他产品只要 zip 符合说明即可被新门户安装。
- 不引入独立「安装包运行时」共享库（可后续再抽）。

## 1. 打包

### 规则

- zip 根目录直接是产物文件（`product.json`、`service.sh` / `service.bat`、`install.*`、`INSTALL.txt` + 业务文件），不套多余外层目录。
- 路径一律 `/`；跳过 `.DS_Store`、`__pycache__`、`.pyc`；禁止写入绝对路径、`..`、盘符、反斜线、符号链接。
- 体积上限 512MB。
- 打包后校验清单：必填 `id` / `title`，`manifestVersion=1`，当前系统对应 `platforms.*.serviceScript` 在产物中存在。
- Unix 打包统一走 Python zip（`path.relative_to(root).as_posix()`），不再依赖系统 `zip` 命令。
- `product.json` 继续保留门户扩展字段（`packageType`、`skills`、`selfUpgrade`、`build` 等）；节点可忽略。

### 本仓库产物

- `service.sh` / `service.bat` 位于 zip 根目录；内部可调用 `scripts/` 完成真实安装。
- 对外只暴露动作：`install` | `start` | `stop` | `restart` | `status` | `uninstall`。
- Unix `service.sh` 改为 POSIX `sh` 可执行；成功时输出约定字样（如 `installed` / `started` / `stopped` / `running` / `uninstalled`）。

### 涉及文件（预期）

- `scripts/pack.sh` / `pack.bat` / `build_and_pack.*`
- `scripts/make_zip.py`（或等价打包入口）
- `scripts/validate_manifest.py`
- `deploy/service.sh` / `deploy/service.bat`（及 build 拷贝进 `dist/` 的逻辑）
- `scripts/README.md`

## 2. 安装 / 更新语义

### 判定（以安装记录为准）

| 操作 | 条件 | 冲突时 |
| --- | --- | --- |
| 安装 | 该 `id` 没有安装记录 | 已有记录 → 拒绝，提示去更新 |
| 更新 | 该 `id` 已有安装记录 | 没有记录 → 拒绝，提示先安装 |

不再用「目录里是否已有 validateFiles」启发式猜测动作。

### 流程

1. 解析 zip → 读 `product.json` → 校验体积、成员路径安全、`validateFiles`、当前系统维护脚本存在。
2. **安装**：解压到目标目录 → 执行 `install` → 写安装记录。
3. **更新**：备份原安装目录 → 解压覆盖 → 执行 `install` → 再执行 `restart` → 成功后更新记录并删除备份；任一步失败则恢复备份、不改记录，脚本输出作为错误展示。
4. **卸载**：先跑 `uninstall`，成功后再删记录（保持现有能力，调用方式对齐）。

### 安装目录

- 优先用户覆盖；否则记录中的目录；再否则 `defaultInstallDir`（`~/…` 展开为当前用户家目录）。
- `selfUpgrade: true` 的门户自升级包：强制落到当前运行目录。

### 涉及文件（预期）

- `server/deploy/manifest.py`（`suggest_action` → 严格判定）
- `server/deploy/service.py`（analyze / apply / 备份回滚）
- `server/deploy/restart_service.py`（维护动作调用）
- 相关 API 路由（`server/main.py`，路径可不变）

## 3. 脚本调用与门户自升级

### 调用约定

- 工作目录 = 安装目录。
- Unix：`sh service.sh <动作>`（不用 `bash`，不传 `--port` / `--force`）。
- Windows：`service.bat <动作>`。
- 退出码必须为 0；非 0 时整段日志当错误，不改安装记录。
- 脚本由 `platforms.<系统>.serviceScript` 决定；缺省 Unix=`service.sh`、Windows=`service.bat`；当前系统没有对应脚本则拒绝。

### 解压后行为

- 安装：只跑 `install`。
- 更新：`install` 成功后再跑 `restart`。
- Windows 与 Unix 一样自动执行（取消「仅提示手动」）。
- 维护页运行/停止/重启/状态/卸载走同一套调用。

### 本仓库 service 脚本

- 端口从 `.env` / 环境变量读取，不再依赖门户传参。
- 内部可继续调平台子脚本；对外参数与退出码遵守约定。

### 门户自升级

- 不解杀当前监听端口；解压并同步静态资源后，延迟约 3 秒后台执行 `install` 再 `restart`。
- 后台调用同样改为规范动作参数（无 `--port` / `--force`）。

## 4. UI / API 与测试

### API

- `POST /api/v1/deploy/analyze`：zip/清单合法时 `ok=true`，并按「有无记录」返回唯一合法 `action=install|upgrade`（不再启发式猜目录）。
- `POST /api/v1/deploy/apply`：若客户端传入的 `action` 与记录推导不一致则拒绝；更新走备份→覆盖→`install`→`restart`→写记录。
- 解压前校验 zip 成员路径安全。
- 已安装列表的维护动作统一走 `serviceScript`。

### 前端

- 解析横幅只显示后端给出的「安装」或「更新」，确认按钮使用该动作，不提供冲突手选。
- 日志展示脚本原文；更新失败提示「已恢复原目录」。
- 门户自升级提示保留。
- 说明：首次安装成功后服务未必已在跑（与节点一致）；用户可在已安装列表点「运行」，或依赖产品 `install` 脚本自行拉起。

### 测试与文档

- 单测：严格安装/更新判定、更新失败回滚、`sh`/`bat` 调用参数、非法 zip 路径拒绝、Windows/Unix 解压后动作计划。
- 修复现有引用不存在的 `post_extract_service_plan` 的测试，改为新语义。
- 更新 `scripts/README.md`，指向 MXOnePeer《安装包说明》。

## 成功标准

1. `./scripts/pack.sh`（或 Windows 等价）产出的 zip 满足说明中的文件与路径约束，可被节点与门户解析。
2. 无记录时只能安装；有记录时只能更新；冲突有明确错误。
3. 更新失败后安装目录内容与记录均恢复/保持更新前状态。
4. 门户调用维护脚本时仅传动作名；Unix 使用 `sh`。
5. Windows 安装/更新自动执行对应脚本。
6. 相关单测通过。

## 风险与兼容

- 已安装但记录丢失的目录：将被视为「未安装」，需重新走安装（或先补记录）；这是严格语义的预期代价。
- 依赖 `--port` / `--force` 的旧手工习惯需改为改 `.env` 或脚本内部默认值。
- 其他产品若仍用 bash-only `service.sh`，在节点用 `sh` 调用时可能失败；不在本次改其他仓库，但门户侧已按 `sh` 调用，建议各产品后续对齐。

## 修订（2026-12-02）：清单文件名

MXOnePeer《安装包说明》已将清单从 `family-product.json` 更名为 `product.json`。

- 门户解析/安装/打包**只认** `product.json`（策略 A，无旧名回退）。
- 本仓库根清单与模板同步改名为 `product.json` / `product.template.json`。
