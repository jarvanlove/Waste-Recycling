# 仓笑 · 废品回收站数字化系统

家庭自营废品回收站（上门回收 + 到店交投并行）的全链路数字化系统。
一部手机管报价和下单，一块屏幕管接单、称重、结算、记账、库存——当天上手，不增加雇人成本。

- **微信小程序（用户端）**：看今日价目、问一问 AI 报价、选品类下单（上门/到店）、查订单与结算记录
- **Web 管理端（站长端）**：订单看板、称重结算台、价目表管理、流水账、库存、基础设置
- **FastAPI 后端**：价目/订单/结算/流水/库存/站点全量 API，PostgreSQL 持久化，Alembic 迁移
- **内嵌 Agent**：问一问 LLM 报价问答（OpenAI 兼容，规则引擎兜底），价目经 tool 查询、卡片规则生成

## 功能总览

| 模块 | 能力 | 版本 |
|---|---|---|
| 价目表 | 按大类分组每日价目（按重 kg / 按件 单位可配），行内批量改价一次保存即全员生效（无发布动作）、涨跌对比 | 0.2.0 / 0.24.0 |
| 订单流 | 小程序下单（估重/报件数 + 地址簿 + 上门时段），看板接单/完成，居民可取消 | 0.3.0 / 0.4.0 |
| 称重结算 | 按品类称重 / 混装一口价双模式，抹零留痕、赊账挂账（强制手机号）、80mm 小票预览与打印；手机专用称重单流 | 0.4.0 / 0.24.0 / 0.25.0 |
| 欠款管理 | 欠款客户列表与角标、往来账本、微信/现金记还款（超额拦截）、CSV 导出；小程序「我的欠款」同步核对 | 0.25.0 |
| 流水账 | 收货支出与卖货收入并列，赊账未付/还款销账单列口径与现金净结余；日期/类型筛选、分页与 CSV 导出 | 0.5.0 / 0.18.0 / 0.25.0 |
| 库存 | 结算自动入库 + 卖货出库，混装批次进度与拆包分拣（≤0.5kg 尾差损耗完结）、净结余守恒、流水筛选分页 | 0.8.0 / 0.18.0 / 0.25.0 |
| 基础设置 | 品类管理（增删改/计价方式/引用守卫删除）、站点信息（小程序实时生效） | 0.9.0 |
| 问一问与通知 | LLM 报价问答与查单卡（未配置/异常回退规则）；配置订阅模板后订单详情可开启微信进度提醒（接单/改期/完成推送） | 0.7.0 / 0.23.0 / 0.25.0 |
| 登录与引擎 | 微信一键登录（code2session，session_key 不落库；mock 开发并行双闸）；问一问多供应商主备链（MiniMax 主 / DeepSeek 备 / 规则兜底），官方 /models 实时选型不写死 | 0.13.0 |

## 工作流程

### 小程序（居民侧）

```mermaid
flowchart TD
  A[打开小程序] --> B{有登录身份?}
  B -->|MOCK 开发 / 已登录| D[首页 · 今日价目]
  B -->|无| C[登录页 · 微信一键登录]
  C -->|wx.login code → 服务端 code2session 换 openid| D
  D --> E{居民意图}
  E -->|先问价| F[问一问 · LLM 报价<br/>主备故障自动规则兜底]
  F -->|按件品类出草稿卡片| G[下单页 · 一键预填]
  E -->|直接下单| G
  G --> H[选品类 · 估重/报件数 · 地址 · 上门时段]
  H --> I[提交订单]
  I --> J[订单页 · 待接单 → 已接单 → 已完成/已结算]
  J --> K[我的 · 结算记录 + 地址簿]
```

### 管理端（站长侧）

```mermaid
flowchart TD
  A[开门 · 价目表发布今日价] --> B[订单看板]
  B -->|小程序上门单| C[称重结算台]
  B -->|到店散客| C
  C -->|实际称重 · 可手改单价<br/>微信/现金收款| D[结算一笔 · 三账同生]
  D --> D1[结算记录 · 居民可见]
  D --> D2[流水账 · 收货支出]
  D --> D3[库存 · 自动入库]
  D3 -->|月底卖货| E[流水账 · 卖货登记<br/>收入 + 挂品类即出库]
  D2 --> G[设置 · 数据维护]
  E --> G
  A --> G
  G --> H[站点信息 / 品类管理 / 问一问引擎]
```

## 技术栈

- **后端**：Python 3.10+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16 / pytest（244 例）
- **管理端**：Vue 3 `<script setup>` / Vite 5 / Element Plus / vitest（79 例）/ 自研 tokens.css 设计变量（留白信任语言）
- **小程序**：微信原生（无框架）/ node 纯函数断言脚本 13 个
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
# 1. 配置：复制 .env.example 为 .env（DATABASE_URL 已有本地默认值；微信/LLM 凭据留空 = 登录 503 + 问一问走规则引擎）

# 2. 后端（server/）
cd server && ./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000

# 3. 管理端（admin/，新终端）
cd admin && npm run dev          # http://localhost:5173，/api 代理到 8000；进入后输站长密码登录（.env 的 ADMIN_PASSWORD，未设回退 ADMIN_TOKEN，需配 SESSION_SECRET）

# 4. 小程序：微信开发者工具导入 miniprogram/（appid: touristappid，已关 urlCheck）

# 5. 测试与验收
cd server && ./.venv/Scripts/python.exe -m pytest -q    # 261 例，自动建删隔离临时库
cd admin && npm test                                    # 103 例
bash scripts/verify-orders.sh                           # 全链路验收（前置 PG 在线，动态空闲端口）

# 数据库迁移（改模型后）
cd server && ./.venv/Scripts/alembic.exe upgrade head
```

## 项目结构

```
├── server/          FastAPI 后端：models / routers / schemas / alembic 迁移 / pytest
├── admin/           Vue3 管理端：views（按原型逐屏）/ api 封装 / vitest
├── miniprogram/     微信原生小程序：pages / utils（纯函数可 node 直测）/ scripts 断言
├── scripts/         review.sh 三镜对抗审查 / verify-orders.sh + verify/*.sh 分段验收 / db/backup-postgres.ps1 原子备份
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
| [CHANGELOG.md](CHANGELOG.md) | 版本级变更记录（0.2.0 → 0.25.0） |

## 路线图

- **V1（已交付）**：下单 → 接单 → 称重 → 结算 → 记账 → 库存 全链路闭环；问一问 LLM 接线（0.10.0，规则兜底）
- **V2（已交付，0.11.0–0.20.0）**：卖货出库与幂等对账、下单选品 id 化、真实微信登录 + LLM 多供应商主备链、HMAC 会话凭证加固、问一问订单查询 Agent、管理端台账/库存筛选导出、工程化审查/验收/备份脚本与热查询复合索引
- **体验整改与经营闭环（已交付，0.21.0–0.25.0）**：verify/pytest 一次性临时库隔离、品牌统一「仓笑」、密码登录准入；小程序与管理端按用户批准的 polish-v1 高保真 Golden 精修；赊账欠款、抹零、混装一口价拆包、80mm 小票、电子结算单、真实时段与核销码、微信订阅提醒全量落地
- **V3**：库存供应链深化（多门店/派单暂不纳入）

## 说明

个人家庭站项目，源码公开供参考。微信资质申请、正式版发布为用户自行办理事项（开发阶段 mock 登录开关已内置）。
