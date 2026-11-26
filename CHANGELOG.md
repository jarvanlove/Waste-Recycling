# CHANGELOG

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
