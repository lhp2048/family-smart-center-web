# 家庭智能中心主控台 SPA（方案 2）设计

**日期：** 2026-09-19  
**范围：** `family-smart-center-web` 前端交互重做

## 目标

`/` 成为浅色家用风格的单页主控台：内嵌 **总览 / 安装升级 / 设置**，桌面与手机同等顺手。宣传页独立；旧 URL 重定向。

## 已确认决策

| 项 | 选择 |
|----|------|
| 形态 | 方案 2：单页壳 + 面板切换 |
| 首屏 | 服务状态总览；安装/宣传次级 |
| 列表交互 | 列表 + 抽屉（桌面右栏常驻，手机底部抽屉） |
| 视觉 | 清爽家用：浅色、大字、少装饰、绿强调（非紫青霓虹） |
| 路由 | `/#overview` `/#deploy` `/#settings` |
| 旧页 | `portal`/`deploy`/`settings` → 对应 hash；API 不变 |

## 架构

- `index.html`：壳 + 三面板 DOM（总览新建；安装/设置复用原页面结构与 ID）
- `js/console.js`：hash 路由、Tab/底栏、总览列表与抽屉
- `js/deploy.js` / `js/settings.js`：导出 `init*`，壳内懒初始化；独立页仍可自启（重定向后主要走壳）
- `js/router.js`：无 hash 时若 `defaultHome=marketing` 跳宣传页；否则进入主控台
- `css/console.css`：浅色主题覆盖 + 壳/列表/抽屉样式（叠加 `portal.css` 以复用部署组件）

## 总览行为

- 数据：`GET /api/v1/portal/products`
- 筛选：全部 / 运行中 / 未安装
- 抽屉：入口按钮、复制地址、Skill 安装；未安装跳转 `#deploy`

## 非目标（本期）

- 不改后端 API / 安装流水线
- 不重做 `marketing.html` 视觉（仅更新导航链到主控台）
- 不做家庭地图式布局
