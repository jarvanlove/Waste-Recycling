# 项目骨架搭建 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 搭起废品回收系统四端（server/admin/miniprogram/agent）+ docker-compose 的可运行骨架，每个端能空跑、有冒烟验证，零业务逻辑。

**Architecture:** monorepo 单仓库。`server/` 为 FastAPI 单体后端（含 agent 模块），PostgreSQL 由 docker-compose 提供；`admin/` 为 Vue3+Vite 管理端，dev 时经 Vite 代理访问后端 `/api`；`miniprogram/` 为微信原生小程序骨架，登录走可配置 mock 开关。所有设计 token（色/字/圆角）从定稿原型提取为单一来源。

**Tech Stack:** Python 3.11 + FastAPI + SQLAlchemy 2.x + Alembic + PostgreSQL 16 (docker) + pytest；Node LTS + Vite 5 + Vue 3 + Element Plus + Pinia + vue-router + axios；微信原生小程序（WXML/WXSS）；Agent 走 OpenAI 兼容协议（默认 DeepSeek）。

**Spec:** `docs/superpowers/specs/2026-11-25-waste-recycling-agent-design.md`（设计文档，骨架要落的表结构以 §6 为准）

## Global Constraints

- 本机 Windows，Python 一律在 conda 环境 `waste-recycling`（Python 3.11）中运行：`source $HOME/anaconda3/etc/profile.d/conda.sh && conda activate waste-recycling`
- 数据库只用 PostgreSQL，禁止 SQLite 兜底（避免方言差异）；连接串走 `.env`，禁止硬编码
- 金额/重量一律 `Numeric(10,2)`，禁止 Float（设计文档 §6 精度决议）
- `orders.user_id` 可空（散客匿名单，设计文档决议）；品类含计价方式字段（按重/按件）
- 小程序 appid 用占位 `touristappid`，禁止真实值；主色 `#2F5D3A`，禁止微信绿（运营规范）
- mock 登录开关默认开启：未配置真实 appid 时小程序不崩溃
- 骨架阶段零业务逻辑：API 返回 501 占位；页面为占位视图
- 圆角规范：控件 3px / 弹窗·选中底 6px / 徽记胶囊 999px / 打印件（表格·分隔线）0px；色板 `#FAFAF7` `#F4F4F1` `#1A1A18` `#2F5D3A`
- 每个 Task 结束提交一次 git；提交信息用 `chore:` 或 `feat(skeleton):` 前缀

## Review Focus

- **Windows + Git Bash 环境**：所有命令必须在 Git Bash 下可跑，conda 激活命令 pinned——Task 1 的验证步骤显式包含。
- **数据库未启动时测试会挂**：测试依赖 Postgres 容器，验收步骤必须先 `docker compose up -d`——Task 1/3 的验证步骤显式包含启动与就绪等待。
- **金额精度丢失**（Numeric vs Float）：模型测试断言 Decimal 两位小数往返——Task 3 的测试步骤显式包含。
- **mock 登录关闭时行为**：`MOCK_LOGIN=false` 且无 appid 时 auth 抛明确错误而非静默——Task 7 的测试步骤显式包含。
- **微信小程序页面四件套缺文件会导致开发者工具报错**：结构检查脚本断言每个页面有 .js/.json/.wxml/.wxss——Task 7 的验证步骤显式包含。

---

### Task 1: Git 仓库 + docker-compose（PostgreSQL）+ .env 约定

**Files:**
- Create: `Waste-Recycling/.gitignore`（Python/Node/小程序/dist/.env 模式）
- Create: `Waste-Recycling/.env.example`（`DATABASE_URL=postgresql+psycopg://waste:waste@localhost:5432/waste_recycling`、注释掉的 `OPENAI_BASE_URL`/`OPENAI_API_KEY`/`OPENAI_MODEL=deepseek-chat`）
- Create: `Waste-Recycling/docker-compose.yml`（services: `db`，image `postgres:16`，env from `.env` 同名变量 `POSTGRES_USER=waste` `POSTGRES_PASSWORD=waste` `POSTGRES_DB=waste_recycling`，ports `5432:5432`，healthcheck `pg_isready -U waste`）

**Interfaces:**
- Produces: 运行中的 Postgres（`localhost:5432`，库 `waste_recycling`）；`.env` 从 `.env.example` 复制（git 忽略 `.env`）

- [ ] **Step 1: git init + .gitignore**

在仓库根：`git init`（默认分支 `main`）；写 `.gitignore`：`__pycache__/`、`.venv/`、`node_modules/`、`dist/`、`.env`、`*.log`、`miniprogram/` 下不忽略任何源码（小程序无 node_modules 习惯）。

- [ ] **Step 2: 写 docker-compose.yml 与 .env.example**（内容按 Interfaces）

- [ ] **Step 3: 启动并等待就绪**

Run: `cp .env.example .env && docker compose up -d && docker compose ps`
Expected: `db` 服务状态 healthy（healthcheck 通过）

- [ ] **Step 4: 连通性验证**

Run: `docker exec $(docker ps -qf name=db) psql -U waste -d waste_recycling -c "select 1"`
Expected: 输出 `1` 一行

- [ ] **Step 5: Commit**

`git add . && git commit -m "chore: git init + postgres via docker-compose"`

---

### Task 2: server 骨架（FastAPI app + /health + 配置 + pytest 冒烟）

**Files:**
- Create: `server/pyproject.toml`（deps: `fastapi`, `uvicorn[standard]`, `sqlalchemy>=2`, `psycopg[binary]`, `pydantic-settings`, `alembic`, `openai`, `httpx`, `pytest`；`[tool.pytest.ini_options] testpaths=["tests"]`）
- Create: `server/app/config.py`（`class Settings(BaseSettings)`：字段 `database_url: str`、`cors_origins: str = "http://localhost:5173"`；`model_config = SettingsConfigDict(env_file=".env", extra="ignore")`；模块级 `get_settings()` lru_cache）
- Create: `server/app/database.py`（`engine = create_engine(get_settings().database_url, pool_pre_ping=True)`、`SessionLocal = sessionmaker(bind=engine)`、`Base = DeclarativeBase`、`def get_db()` 生成器 yield Session）
- Create: `server/app/main.py`（`app = FastAPI(title="waste-recycling")`；CORS middleware 按 `cors_origins` 逗号拆分；`GET /health` 返回 `{"status":"ok"}`；**本任务不 mount routers**）
- Create: `server/tests/__init__.py`、`server/tests/conftest.py`（`from app.main import app`；`client = TestClient(app)` fixture）、`server/tests/test_health.py`

**Interfaces:**
- Produces: `app.main:app`（uvicorn 入口：`uvicorn app.main:app --reload --port 8000`，工作目录 `server/`）；`app.config.get_settings()`；`app.database.Base`/`get_db`（Task 3 的模型与 Task 4 的 routers 依赖）

- [ ] **Step 1: 写失败测试** `tests/test_health.py`：`def test_health(): assert client.get("/health").status_code == 200; assert client.get("/health").json() == {"status": "ok"}`

- [ ] **Step 2: 确认失败**

Run: `cd server && pytest tests/test_health.py -v`
Expected: FAIL（`ModuleNotFoundError: app` 或 404）

- [ ] **Step 3: 创建 conda 环境并实现**

`conda create -n waste-recycling python=3.11 -y && conda activate waste-recycling && cd server && pip install -e ".[dev]"`（pyproject 带 `[project.optional-dependencies] dev=["pytest","httpx"]`；若无 editable 配置则 `pip install -r` 等价的显式安装）。按 Interfaces 写四个文件。

- [ ] **Step 4: 确认通过**

Run: `pytest tests/test_health.py -v` → PASS；再 Run: `uvicorn app.main:app --port 8000`（后台）后 `curl -s http://localhost:8000/health` → `{"status":"ok"}`

- [ ] **Step 5: Commit** `feat(skeleton): fastapi app with /health smoke`

---

### Task 3: 数据模型（设计文档 §6 全表）+ Alembic 首迁移

**Files:**
- Create: `server/app/models/__init__.py`、`server/app/models/entities.py`
- Create: `server/alembic.ini`、`server/alembic/env.py`（target_metadata = Base.metadata，URL 从 `get_settings().database_url` 读）、`server/alembic/script.py.mjs`（不需要，脚本目录即可）
- Test: `server/tests/test_models.py`

**Interfaces:**
- Consumes: `app.database.Base`、`get_settings().database_url`（Task 2）
- Produces: 模型类（后续 routers/业务任务的接口）：`User(id, openid unique, nickname, phone, created_at)`；`Category(id, name, parent_id 可空自引用, pricing_type: str # "weight"|"unit", sort)`；`PriceList(id, effective_date unique)`；`PriceItem(id, price_list_id FK, category_id FK, unit_price Numeric(10,2), unit str # "kg"|"台")`；`Order(id, order_no unique, type: str # "pickup"|"dropoff", status: str, user_id FK 可空, address, time_slot, created_at)`；`OrderItem(id, order_id FK, category_id FK, pricing_type str, weight Numeric(10,2) 可空, quantity int 可空, unit_price Numeric(10,2), amount Numeric(10,2))`；`Settlement(id, order_id FK 可空, method: str # "wechat_transfer"|"cash", amount Numeric(10,2), created_at)`；`InventoryFlow(id, category_id FK, direction: str # "in"|"out", weight Numeric(10,2), note, created_at)`；`AgentSession(id, user_id FK 可空, created_at)`、`AgentMessage(id, session_id FK, role: str, content, created_at)`

- [ ] **Step 1: 写失败测试** `test_models.py`：
  - `test_tables_created`：`Base.metadata.create_all(engine)` 后 `inspect(engine).get_table_names()` 包含上表 10 张
  - `test_decimal_precision`：插入 `PriceItem(unit_price=Decimal("1.20"))` 后读回 `== Decimal("1.20")`（两位小数往返）
  - `test_order_user_nullable`：插 `Order(type="dropoff", status="done", user_id=None)` 成功

- [ ] **Step 2: 确认失败**（模型不存在 → ImportError）

- [ ] **Step 3: 实现 entities.py**（按 Interfaces 的字段清单；字符串状态字段先不加 DB 约束，骨架阶段保持简单）

- [ ] **Step 4: 测试通过**

Run: `pytest tests/test_models.py -v` → 3 PASS（测试前确保 `docker compose up -d`）

- [ ] **Step 5: Alembic 初始化与首迁移**

Run: `cd server && alembic init alembic`（先按 Interfaces 调整 env.py）→ `alembic revision --autogenerate -m "init schema"` → `alembic upgrade head` → `alembic current` 显示 revision id

- [ ] **Step 6: Commit** `feat(skeleton): sqlalchemy models + alembic init migration`

---

### Task 4: API 路由骨架（prices/orders/settlements/agent，501 占位）

**Files:**
- Create: `server/app/routers/__init__.py`、`prices.py`、`orders.py`、`settlements.py`
- Modify: `server/app/main.py`（mount：`app.include_router(prices.router, prefix="/api/prices", tags=["prices"])`，orders/settlements 同理）
- Create: `server/tests/test_routers.py`

**Interfaces:**
- Consumes: `app.main:app`（Task 2）、`get_db`（Task 2）
- Produces: 路由前缀约定（admin/miniprogram 的前端 http 层依赖）：`GET /api/prices/today`、`GET /api/orders`、`POST /api/orders`、`POST /api/settlements`，骨架期一律 `501 {"detail":"not implemented"}`

- [ ] **Step 1: 写失败测试**：对上述 4 个端点断言 `status_code == 501`

- [ ] **Step 2: 确认失败**（404）

- [ ] **Step 3: 实现三个 router 文件**（每个：`router = APIRouter()` + 对应端点函数返回 `HTTPException(status_code=501, detail="not implemented")`）；main.py include

- [ ] **Step 4: 测试通过** `pytest tests/test_routers.py -v` → PASS

- [ ] **Step 5: Commit** `feat(skeleton): api router stubs returning 501`

---

### Task 5: Agent 模块骨架（OpenAI 兼容客户端 + 工具定义）

**Files:**
- Create: `server/app/agent/__init__.py`、`server/app/agent/client.py`、`server/app/agent/tools.py`
- Modify: `server/app/config.py`（新增 `openai_base_url: str = ""`、`openai_api_key: str = ""`、`openai_model: str = "deepseek-chat"`）
- Create: `server/app/routers/agent.py`（`POST /api/agent/chat` → 501，挂进 main.py）
- Test: `server/tests/test_agent.py`

**Interfaces:**
- Consumes: `get_settings()`（Task 2 + 本任务新增字段）
- Produces: `agent.client.ChatClient`（`__init__(base_url, api_key, model)`；`chat(messages: list[dict]) -> str` 方法体骨架 raise NotImplementedError(" wired in V1.2")）；`agent.tools.TOOL_SPECS: list[dict]`（OpenAI tools 格式两条：`get_today_prices`（参数 `category_name: str`）、`get_order`（参数 `order_no: str`），description 中文）

- [ ] **Step 1: 写失败测试**：
  - `test_tool_specs_shape`：`len(TOOL_SPECS) == 2`；每条含 `type=="function"`、`function.name` 在 `{"get_today_prices","get_order"}`、`function.parameters.type=="object"`
  - `test_client_init`：`ChatClient(base_url="https://x", api_key="k", model="m")` 属性可读
  - `test_agent_chat_501`：`POST /api/agent/chat` → 501

- [ ] **Step 2–4: 实现至测试全过**

- [ ] **Step 5: Commit** `feat(skeleton): agent client wrapper + tool specs`

---

### Task 6: admin 骨架（Vue3 + Element Plus，五路由占位 + 设计 token）

**Files:**
- Create: `admin/package.json`（`vue@^3`, `vite@^5`, `@vitejs/plugin-vue`, `element-plus`, `vue-router@^4`, `pinia`, `axios`；scripts: `dev`/`build`/`test`（`test` 用 `vitest run` + `jsdom` + `@vue/test-utils`））
- Create: `admin/vite.config.ts`（plugin-vue；`server.proxy = {"/api": "http://localhost:8000"}`）
- Create: `admin/index.html`、`admin/src/main.ts`（createApp + pinia + element-plus + router）、`admin/src/App.vue`（el-container：侧边 el-menu 五项：订单看板/称重结算台/价目表/流水账/设置，router-link）
- Create: `admin/src/router/index.ts`（五条路由 → `views/OrdersView.vue` 等占位组件）
- Create: `admin/src/views/` 五个占位 View（每文件：`<template><div class="page-title">订单看板（骨架）</div></template>`）
- Create: `admin/src/api/http.ts`（axios.create `baseURL: "/api"`）
- Create: `admin/src/styles/tokens.css`（`:root` 变量：`--paper:#FAFAF7; --board:#F4F4F1; --ink:#1A1A18; --pine:#2F5D3A; --radius-control:3px; --radius-panel:6px; --radius-pill:999px`；body 背景 `--paper`）
- Test: `admin/src/views/__tests__/smoke.test.ts`（mount OrdersView 断言文本存在）

**Interfaces:**
- Produces: `npm run dev` 于 `http://localhost:5173`；`/api` 代理到 8000；路由路径 `/orders` `/desk` `/prices` `/ledger` `/settings`（Task 8 联调用）

- [ ] **Step 1: 写失败测试** smoke.test.ts（mount OrdersView 含"骨架"文本）

- [ ] **Step 2: 确认失败**（`npm test` 报缺依赖/文件）

- [ ] **Step 3: 脚手架与实现**（`npm install` 后按 Files 写）

- [ ] **Step 4: 测试通过 + 构建通过**

Run: `npm test` → PASS；`npm run build` → `dist/` 生成无报错

- [ ] **Step 5: Commit** `feat(skeleton): vue3 admin shell with 5 routes + design tokens`

---

### Task 7: miniprogram 骨架（页面清单 + mock 登录 + 请求封装）

**Files:**
- Create: `miniprogram/project.config.json`（`appid: "touristappid"`，`setting.urlCheck: false`）
- Create: `miniprogram/app.json`（pages: `pages/home/home`（home 带 tabBar）`pages/orders/orders` `pages/mine/mine` `pages/sell/sell` `pages/ask/ask` `pages/order-detail/order-detail`；`tabBar.list` 三项：首页/订单/我的，selectedColor `#2F5D3A`）
- Create: `miniprogram/app.js` / `app.wxss`（全局背景 `#FAFAF7`、主色变量注释）
- Create: `miniprogram/config.js`（`BASE_URL: "http://localhost:8000"`、`MOCK_LOGIN: true`、导出）
- Create: `miniprogram/utils/request.js`（`request({url, method, data})` Promise 封装 wx.request，header 带 `X-Openid`）
- Create: `miniprogram/utils/auth.js`（`login()`：`MOCK_LOGIN===true` 时 resolve `"mock-openid-001"`；否则抛 `Error("真实微信登录未配置：请设置 appid 或开启 MOCK_LOGIN")`）
- Create: 六个页面目录各自四件套（.js/.json/.wxml/.wxss），wxml 占位 `<view class="page">页面名（骨架）</view>`
- Create: `miniprogram/scripts/check-structure.mjs`（node 脚本：读 app.json，断言每个 page 路径四件套齐全、tabBar 2–5 项、selectedColor 为 `#2F5D3A`）
- Test: 即 check-structure.mjs

**Interfaces:**
- Produces: 页面路径清单（原型五屏还原任务依赖）；`utils/auth.js: login() -> Promise<string>`；`utils/request.js: request(options) -> Promise<any>`

- [ ] **Step 1: 写结构检查脚本**（按 Files 描述）

- [ ] **Step 2: 确认失败**（页面目录不存在 → 脚本 exit 1）

- [ ] **Step 3: 实现骨架文件**（按 Files）

- [ ] **Step 4: 结构检查通过**

Run: `node miniprogram/scripts/check-structure.mjs` → exit 0

- [ ] **Step 5: auth 单测**（node：`node -e "import('./miniprogram/utils/auth.js').then(async m => { global.wx = { getStorageSync: () => '', setStorageSync: () => {} }; console.log(await m.login()) })"` → 输出 `mock-openid-001`；再把 MOCK_LOGIN 改 false 跑同命令应抛明确错误，测完改回 true）

- [ ] **Step 6: Commit** `feat(skeleton): miniprogram pages + mock login + request wrapper`

---

### Task 8: 骨架联调验收 + CHANGELOG

**Files:**
- Modify: `CHANGELOG.md`（仓库根，按全局 CLAUDE.md 的版本变更格式记骨架版本）
- Modify: `README.md`（Create：四端启动命令速查）

**Interfaces:**
- Consumes: Task 1–7 全部产物

- [ ] **Step 1: 后端起服务**

Run: `docker compose up -d && cd server && uvicorn app.main:app --port 8000`（后台）
Expected: `curl -s http://localhost:8000/health` → `{"status":"ok"}`；`curl -s http://localhost:8000/api/prices/today` → 501 JSON

- [ ] **Step 2: 管理端起 dev**

Run: `cd admin && npm run dev`（后台）
Expected: `curl -s http://localhost:5173/orders` 返回 HTML；`curl -s http://localhost:5173/api/prices/today`（经代理）→ 501 JSON

- [ ] **Step 3: 小程序结构复查**

Run: `node miniprogram/scripts/check-structure.mjs` → exit 0

- [ ] **Step 4: 全量测试**

Run: `cd server && pytest -v`（全部 PASS）；`cd admin && npm test`（PASS）

- [ ] **Step 5: 写 CHANGELOG.md（骨架版本条目）与 README.md（启动速查）**

- [ ] **Step 6: Commit** `chore: skeleton integration verified + docs`

---

## Self-Review 记录

1. **Spec 覆盖**：骨架目标是"四端可空跑+冒烟"，设计文档 §6 十张表全部落为 Task 3 模型（含散客可空、按重/按件、Numeric(10,2)）；§8 Agent 工具两条落为 Task 5；页面清单（小程序 6 页、管理端 5 模块）落为 Task 6/7。骨架阶段不实现的功能（业务逻辑、真实微信登录、LLM 调用）均为计划外，非缺口。
2. **Step 扫描**：无 TBD/暧昧行；每个 code step 给出确切签名或确切文件清单。
3. **类型一致**：`get_settings()`、`Base`、`get_db` 命名贯穿 Task 2→5；`login()`/`request()` 签名在 Task 7 定义、无下游冲突；路由前缀在 Task 4 定义、Task 6 代理与 Task 8 验收一致。
4. **Review Focus**：五条均已在对应 Task 的测试/验证步骤显式落地（见各条括号）。
5. **篇幅**：计划远短于实现代码；无整段函数体，只签名+断言+文件清单。
