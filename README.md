# 青山回收 · 废品回收站数字化系统

家庭自营废品回收站（上门回收 + 到店交投并行）的全链路数字化系统。
一部手机管报价和下单，一块屏幕管接单、称重、结算、记账、库存——当天上手，不增加雇人成本。

- **微信小程序（用户端）**：看今日价目、问一问 AI 报价、选品类下单（上门/到店）、查订单与结算记录
- **Web 管理端（站长端）**：订单看板、称重结算台、价目表管理、流水账、库存、基础设置
- **FastAPI 后端**：价目/订单/结算/流水/库存/站点全量 API，PostgreSQL 持久化，Alembic 迁移
- **内嵌 Agent**：问一问 LLM 报价问答（OpenAI 兼容，规则引擎兜底），价目经 tool 查询、卡片规则生成

## 功能总览

| 模块 | 能力 | 版本 |
|---|---|---|
| 价目表 | 按大类分组每日价目（按重 kg / 按件 台），调价留痕、发布生效、涨跌对比 | 0.2.0 |
| 订单流 | 小程序下单（估重/报件数 + 地址簿 + 上门时段），看板接单/完成，居民可取消 | 0.3.0 / 0.4.0 |
| 称重结算 | 上门单按实际称重结算（可手改单价），到店散客直接开单收款（微信/现金） | 0.4.0 |
| 流水账 | 收货支出与卖货收入并列，今日/本周汇总，卖货登记（可挂品类即出库） | 0.5.0 / 0.11.0 |
| 库存 | 结算自动入库 + 卖货出库，净结余聚合，双向最近流水 | 0.8.0 / 0.11.0 |
| 基础设置 | 品类管理（增删改/计价方式/引用守卫删除）、站点信息（小程序实时生效） | 0.9.0 |
| 问一问 | LLM 报价问答（未配置/异常自动回退规则引擎），按件品类出草稿卡片一键预填下单 | 0.7.0 / 0.10.0 |

## 技术栈

- **后端**：Python 3.10+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16 / pytest（128 例）
- **管理端**：Vue 3 `<script setup>` / Vite 5 / Element Plus / vitest（47 例）/ 自研 tokens.css 设计变量（留白信任语言）
- **小程序**：微信原生（无框架）/ node 纯函数断言脚本 11 个
- **设计**：高保真原型单文件（`design-demos/`），方向一「留白信任」盲选定稿，页面实现逐屏对照

## 系统架构

```
微信小程序                Web 管理端
(miniprogram/)            (admin/)
     │ X-Openid               │ X-Admin-Token
     └──────────┬─────────────┘
                ▼
        FastAPI 单体 (server/)
        价目 · 订单 · 结算 · 流水
        库存 · 品类 · 站点 · Agent
                │
                ▼
        PostgreSQL 16 (pg_ctl)
```

单体 deliberately：家庭站单站长、单门店，无多租户/多角色，V3 前不拆服务。结算与入库同生共死（单事务），三账（流水/库存/结算记录）同源。

## 快速开始（本地开发，禁止 Docker）

前置：本机 PostgreSQL 16（`pg_ctl start -D <data目录>`，存在 `waste` 角色与 `waste_recycling` 库）、Python 3.10+、Node 18+。

```bash
# 1. 配置：复制 .env.example 为 .env（DATABASE_URL 已有本地默认值；Agent 的 OPENAI_* 留空即未配置）

# 2. 后端（server/）
cd server && ./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000

# 3. 管理端（admin/，新终端）
cd admin && npm run dev          # http://localhost:5173，/api 代理到 8000

# 4. 小程序：微信开发者工具导入 miniprogram/（appid: touristappid，已关 urlCheck）

# 5. 测试与验收
cd server && ./.venv/Scripts/python.exe -m pytest -q    # 128 例
cd admin && npm test                                    # 43 例
bash scripts/verify-orders.sh                           # 全链路验收（前置 PG 在线，自起 8010）

# 数据库迁移（改模型后）
cd server && ./.venv/Scripts/alembic.exe upgrade head
```

## 项目结构

```
├── server/          FastAPI 后端：models / routers / schemas / alembic 迁移 / pytest
├── admin/           Vue3 管理端：views（按原型逐屏）/ api 封装 / vitest
├── miniprogram/     微信原生小程序：pages / utils（纯函数可 node 直测）/ scripts 断言
├── scripts/         verify-orders.sh 全链路验收（唯一标记对累积库幂等）
├── design-demos/    高保真原型（单文件离线可开，含可交互管理端/小程序版）
├── qa/              UI 治理证据（实现 vs 原型并排截图、visual-qa、accessibility）
└── docs/            实现计划（docs/superpowers/plans/）+ 设计文档
```

## 文档

| 文件 | 内容 |
|---|---|
| [PRODUCT_SPEC.md](PRODUCT_SPEC.md) | 产品范围、双主流程、V2 非目标 |
| [DEPLOYMENT.md](DEPLOYMENT.md) | 店里 Windows 单机部署步骤、环境变量、回滚 |
| [OPERATIONS.md](OPERATIONS.md) | 健康检查、常见事故、备份恢复 |
| [TESTING.md](TESTING.md) | 全部验证命令与最小验证矩阵 |
| [CHANGELOG.md](CHANGELOG.md) | 版本级变更记录（0.2.0 → 0.11.0） |

## 路线图

- **V1（已交付）**：下单 → 接单 → 称重 → 结算 → 记账 → 库存 全链路闭环；问一问 LLM 接线（0.10.0，规则兜底）
- **V2 进行中**：库存出库 + 结算幂等键（0.11.0 已交付）；候选——真实微信登录、按 category_id 选品重构
- **V3**：库存供应链深化（多门店/派单暂不纳入）

## 说明

个人家庭站项目，源码公开供参考。微信资质申请、正式版发布为用户自行办理事项（开发阶段 mock 登录开关已内置）。
