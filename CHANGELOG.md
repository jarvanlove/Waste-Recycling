# CHANGELOG

## [0.2.0-prices] - 2026-12-02

### 功能
- 第一条真实业务链路：价目表
- `GET /api/prices/today`：当日价目，无当日价目回退最近一份历史价目，空库返回空列表；金额 JSON 序列化为字符串保两位小数
- 管理端调价 API：`GET /api/prices/categories`（全品类含未定价）、`PUT /api/prices/today`（upsert 当天价目）、`GET /api/prices/changes`（调价记录）
- 新表 `price_change_logs`（时间+旧值+新值，spec 对账要求）：只有价格实际变化才写记录，同价重复提交幂等
- 管理端价目表页：16 品类分 5 大类表格、行内调价、保存只提交改动行、每行调价记录抽屉（UI 治理 U1，证据见 docs/design/qa/prices-admin-u1/）
- 小程序首页：今日价目分大类卡片 + 卖废品/问价助手入口 + 空态文案
- 品类种子脚本 `server/scripts/seed_categories.py`（幂等；`--with-demo-prices` 写示例价）
- 可复用验收脚本 `scripts/verify-prices.sh`（数据库→迁移→种子→API 调价回环→管理端代理→三套件）

### 设计原理
- 调价只写当天价目，直接生效（spec：站长调价即时生效）；未来生效日排期 V1 从简不做
- 测试用"单事务 + 依赖覆盖 + 回滚"模式，绝不污染开发库（吸取骨架期 drop_all 删表教训）

### 注意事项
- 品类集为常见默认值，写在 `seed_categories.py` 顶部，后续"设置"模块再做品类管理界面
- UI 视觉基线已落 `docs/design/UI_VISUAL_BASELINE.json`（dir-1 留白信任，2026-11-25 批准）

## [0.1.0-skeleton] - 2026-11-26

### 功能
- 四端骨架落地：server（FastAPI + SQLAlchemy 2 + Alembic）、admin（Vue3 + Vite + Element Plus）、miniprogram（微信原生 6 页）、agent 模块（OpenAI 兼容客户端封装 + 2 条工具定义）
- 数据模型：设计文档 §6 全部 10 张表（users / categories / price_lists / price_items / orders / order_items / settlements / inventory_flows / agent_sessions / agent_messages），金额一律 Numeric(10,2)
- API 占位：/api/prices/today、/api/orders（GET+POST）、/api/settlements、/api/agent/chat 统一 501 `{"detail":"not implemented"}`
- 管理端 5 路由占位（/orders /desk /prices /ledger /settings）+ 设计 token CSS（松绿 #2F5D3A / 冷纸白 #FAFAF7）
- 小程序：3 项 tabBar（selectedColor #2F5D3A）、mock 登录（MOCK_LOGIN 开关）、X-Openid 请求封装

### 设计原理
- 骨架阶段零业务逻辑：路由全部 501，模型只做结构正确性测试（Decimal 两位小数往返、散客订单 user_id 可空）
- 小程序 utils 用 CommonJS，保证 Node 可直接 require 单测
- order_no 骨架阶段可空，业务任务再补单号生成规则

### 注意事项
- 本地开发禁止起 Docker：PostgreSQL 用本机 pg_ctl 起（C:\Work\application\PostgreSQL\16），waste/waste 连 waste_recycling
- 首迁移 revision `2e529e709599`，`alembic upgrade head` 已应用
- 小程序为 touristappid 占位，真实 appid 与微信登录属资质事务，开发阶段不处理
