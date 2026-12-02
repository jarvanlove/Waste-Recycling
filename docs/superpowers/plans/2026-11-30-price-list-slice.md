# 价目表链路（V1 切片 1）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 打通第一条真实业务链路：品类与当日价目入库 → `GET /api/prices/today` 返回真实数据 → 管理端价目表页可调价（带修改记录）→ 小程序首页分大类展示今日价目。

**Architecture:** 沿用骨架：`server/` FastAPI + SQLAlchemy 2 + Alembic；`admin/` Vue3 + Element Plus；`miniprogram/` 微信原生。调价 = upsert 当天 PriceList（`effective_date` 唯一约束兜底），价格实际变化才写 `price_change_logs`。前端只读 `/api/prices/today`，管理端读写 `/api/prices/*`。

**Tech Stack:** FastAPI / SQLAlchemy 2 / Alembic / pytest + httpx；Vue3 + Element Plus + vitest；微信原生 + Node 结构检查。

**Spec:** `docs/superpowers/specs/2026-11-25-waste-recycling-agent-design.md`（§6 数据模型、§7 页面清单、计价规则）

## Global Constraints

- 禁止启动本地 Docker；数据库用本机 PostgreSQL（`pg_ctl start -D C:/Work/application/PostgreSQL/16/data`），waste/waste 连 waste_recycling
- 金额一律 `Numeric(10,2)` / Python `Decimal`，禁止 Float
- Windows + Git Bash；Python 用 `server/.venv`（3.10）；npm 命令需 `export PATH="/c/Work/application/NodeJs:$PATH"`
- 小程序 appid 为 `touristappid`、MOCK_LOGIN=true；真实微信登录不做
- 计价规则（spec §6）：以称重成交时当日价为准；当天盘中调价直接改当天价目并保留修改记录（时间+旧值+新值）
- UI 文案中文；管理端沿用 tokens.css（松绿 #2F5D3A / 冷纸白 #FAFAF7 / R1 3px / R2 6px）

## Review Focus

- **金额经 JSON 往返丢精度**：`PUT /api/prices/today` 收 `"12.50"` 字符串或 `12.5` 数字都必须存为 Decimal("12.50")——Task 3 测试显式断言
- **当天无价目**：回退用最近一份历史价目；全库无任何价目时返回空 items 而非 500——Task 2 测试显式覆盖两种
- **幂等调价**：同一价格重复 PUT 不产生重复 PriceList、不写假日志——Task 3 测试显式覆盖
- **未定价品类**：管理端表格要显示全部品类（未定价显示"未定价"），小程序只显示已定价品类——Task 3/5 各自断言
- **接口失败/空数据时小程序不白屏**：显示空态文案——Task 5 的纯函数测试覆盖

---

### Task 1: price_change_logs 模型 + 迁移 + 品类种子脚本

**Files:**
- Modify: `server/app/models/entities.py`（新增 `PriceChangeLog`）
- Modify: `server/app/models/__init__.py`（导出）
- Create: `server/alembic/versions/<new>_price_change_logs.py`（autogenerate）
- Create: `server/scripts/seed_categories.py`
- Test: `server/tests/test_seed.py`

**Interfaces:**
- Produces: `PriceChangeLog(id, price_item_id FK price_items.id, old_price Numeric(10,2), new_price Numeric(10,2), changed_at server_default=func.now())`
- Produces: `python scripts/seed_categories.py [--with-demo-prices]`——幂等（按 `(name, parent_id)` upsert），连跑两次行数不变；品类集（可调，写死在脚本顶部）：
  - 纸类：纸板(kg)、报纸(kg)、书本杂志(kg)
  - 金属：废铁(kg)、铜(kg)、铝(kg)、不锈钢(kg)
  - 塑料：塑料瓶(kg)、硬塑料(kg)、塑料膜(kg)
  - 家电（pricing_type="unit"）：旧空调(台)、旧冰箱(台)、旧洗衣机(台)、旧电视(台)
  - 其他：废玻璃(kg)、旧衣物(kg)
  - `--with-demo-prices`：额外写入当天 PriceList 示例价（注释标明"示例价，管理端可改"）

- [ ] **Step 1: 写失败测试** `test_seed.py`：连跑两次 seed（函数级调用，不 fork 进程）→ `Category` 总数不变且 >0；存在 parent 为空的"金属"大类与其下 pricing_type 正确的子类
- [ ] **Step 2: 确认失败**（模块不存在）
- [ ] **Step 3: 实现模型 + `alembic revision --autogenerate` + upgrade head + 种子脚本**
- [ ] **Step 4: 测试通过 + `alembic current` 显示新 head**
- [ ] **Step 5: Commit** `feat(prices): price change log model + category seed script`

### Task 2: GET /api/prices/today 真实实现

**Files:**
- Modify: `server/app/routers/prices.py`
- Create: `server/app/schemas.py`（`PriceItemOut`、`TodayPricesOut`，pydantic，`unit_price: Decimal`）
- Test: `server/tests/test_prices_today.py`

**Interfaces:**
- Produces（Task 4/5 依赖的响应形状）:
  `GET /api/prices/today` → `{"date": "YYYY-MM-DD", "items": [{"category_id": int, "category_name": str, "parent_name": str | null, "pricing_type": "weight"|"unit", "unit_price": "12.50", "unit": "kg"|"台"}]}`（unit_price JSON 序列化为字符串，保两位小数）
- 取数规则：`effective_date == today` 的 PriceList；无则最近一份 `< today`；全无则 `items: []`

- [ ] **Step 1: 写失败测试**（三例）：空库 → 200 且 `items == []`；只有昨天的价目 → 返回昨天数据（回退）；今天+昨天都有 → 只返回今天的。测试数据在单事务内插入并回滚（沿用 test_models 的 rollback 模式，不再 drop_all）
- [ ] **Step 2: 确认失败**（501）
- [ ] **Step 3: 实现**：查询 PriceList（join PriceItem、Category、parent Category），按上述规则取数；`unit_price` 用 `Decimal` 序列化为 `str(x)` 保两位
- [ ] **Step 4: 测试通过** `pytest tests/test_prices_today.py -v` → 3 PASS
- [ ] **Step 5: Commit** `feat(prices): real /api/prices/today with fallback to latest list`

### Task 3: 管理端调价 API（categories 树 + PUT 调价 + 调价记录）

**Files:**
- Modify: `server/app/routers/prices.py`
- Test: `server/tests/test_prices_admin.py`

**Interfaces:**
- Consumes: Task 1 的 `PriceChangeLog`、Task 2 的 schemas
- Produces:
  - `GET /api/prices/categories` → `{"items": [{"category_id", "name", "parent_name", "pricing_type", "unit_price": str|null, "unit": str|null}]}`——**全部品类**（未定价 `unit_price: null`），管理端表格用
  - `PUT /api/prices/today`，body `{"items": [{"category_id": int, "unit_price": Decimal}]}` → upsert 当天 PriceList + PriceItem（unit 按 pricing_type 默认：weight→"kg"，unit→"台"）；**价格实际变化才写 PriceChangeLog**；响应同 GET categories。只写当天价目——未来生效日排期 V1 从简不做，留待后续任务
  - `GET /api/prices/changes?category_id=<id>` → `{"items": [{"old_price": str, "new_price": str, "changed_at": iso}]}` 倒序

- [ ] **Step 1: 写失败测试**（四例）：PUT 新建当天价目并可 GET 回读；改价写日志（old/new 正确）；同价重复 PUT 不写日志、PriceList 仍只有一份；`unit_price` 传 `"12.50"` 与 `12.5` 都存为 Decimal("12.50")（JSON 字符串/数字两种形态）
- [ ] **Step 2: 确认失败**（404/501）
- [ ] **Step 3: 实现**（pydantic `Decimal` 字段接收；upsert 逻辑：get-or-create 当天 PriceList，逐 item get-or-create PriceItem，比对旧价）
- [ ] **Step 4: 测试通过** → 4 PASS，全套 `pytest` 仍全绿
- [ ] **Step 5: Commit** `feat(prices): admin price management API with change log`

### Task 4: 管理端价目表页（U1，按 tokens + 原型）

**Files:**
- Modify: `admin/src/views/PricesView.vue`（替换占位）
- Create: `admin/src/api/prices.ts`（`fetchCategories()`、`saveTodayPrices(items)`、`fetchChanges(categoryId)`，走 `api/http.ts`）
- Test: `admin/src/views/__tests__/prices.test.ts`

**Interfaces:**
- Consumes: Task 3 三个端点；骨架 `api/http.ts`（baseURL `/api`）
- UI 治理：动手前跑 `otw.py ui assess` + `otw.py ui init --task-id prices-admin-u1`（PYTHONUTF8=1 调 `otw.py`），生成/遵循 `docs/design/UI_CONTRACT.md`；视觉沿用 tokens.css 与原型 `design-demos/dir-1-admin.src.html` 的价目表区块

- [ ] **Step 1: 写失败测试**（vitest，mock `api/prices.ts`）：渲染分组表格行数正确；未定价行显示"未定价"；改一行价后点保存 → `saveTodayPrices` 仅收到改动行
- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现页面**：el-table 平铺（大类列 + 品类列 + 计价方式 + 当前价 + 单位），行内 el-input-number 调价，顶部"保存调价"按钮（仅提交改动行，成功后刷新），每行"记录"按钮开 drawer 显示 `fetchChanges` 结果；空数据/加载失败显示空态文案
- [ ] **Step 4: 测试通过 + `npm run build` 无报错 + 浏览器人工核对一次（Playwright 截图留证，U1 close 证据）**
- [ ] **Step 5: Commit** `feat(admin): price list page with inline adjustment + change history`

### Task 5: 小程序首页今日价目

**Files:**
- Modify: `miniprogram/pages/home/home.js/.wxml/.wxss`
- Create: `miniprogram/utils/group-prices.js`（纯函数：items → 按 parent_name 分组，未定价过滤）
- Test: `miniprogram/scripts/test-group-prices.mjs`（node 直跑纯函数断言）

**Interfaces:**
- Consumes: Task 2 响应形状；骨架 `utils/request.js`
- Produces: `groupPrices(items) -> [{parent_name, items: [...]}]`（parent_name 为 null 归入"其他"）

- [ ] **Step 1: 写失败测试** `test-group-prices.mjs`：分组正确、null parent 归"其他"、空数组返回空、unit_price 字符串原样展示不转 Number
- [ ] **Step 2: 确认失败**
- [ ] **Step 3: 实现页面**：onShow 拉 `/api/prices/today`；成功渲染分大类卡片列表（松绿主色、tokens 圆角）；空/失败显示"今日价目暂未更新，请稍后再来"；底部"卖废品"按钮跳 sell 页、"问价助手"入口跳 ask 页（均占位页）
- [ ] **Step 4: 测试通过** `node miniprogram/scripts/test-group-prices.mjs` + `check-structure.mjs` exit 0
- [ ] **Step 5: Commit** `feat(mp): home page shows today's prices grouped by category`

### Task 6: 联调验收 + CHANGELOG

**Files:**
- Modify: `CHANGELOG.md`（`[0.2.0-prices]` 条目）
- Modify: `.superpowers/` 外无；验收脚本沿用并扩展 task8-verify 模式（新脚本 `scripts/verify-prices.sh`，入库可复用）

- [ ] **Step 1: 起服务**：pg_isready → `seed_categories.py --with-demo-prices` → uvicorn 后台
- [ ] **Step 2: API 冒烟**：`curl /api/prices/today` 有数据；`curl -X PUT /api/prices/today` 改一行价 → 再 GET 反映新价；`curl /api/prices/changes?category_id=X` 有日志
- [ ] **Step 3: 管理端**：vite 后台 → 浏览器打开价目表页 → 调价保存 → 记录 drawer 有内容（Playwright 截图留证）
- [ ] **Step 4: 小程序**：`node scripts/check-structure.mjs` + 分组单测通过
- [ ] **Step 5: 全量测试**：server `pytest` 全绿 + admin `npm test` 全绿
- [ ] **Step 6: 写 CHANGELOG（0.2.0-prices）+ Commit** `chore: prices slice integration verified`
