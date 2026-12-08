# 库存切片 Implementation Plan（0.8.0-inventory）

**Goal:** 结算成功即按明细逐品类自动写 `inventory_flows` 入库流水（含 walkin 与上门单两模式）；新增 `GET /api/inventory` 按品类聚合查询；管理端新增「库存」页（菜单第六项，价目表后）。

**Architecture:** 一条 Alembic 迁移给 `inventory_flows` 加 `quantity` + `settlement_id FK` 并将 `weight` 改可空；`create_settlement` 单事务内在插 OrderItem 的同循环插 InventoryFlow(direction="in")，共享同一 commit/rollback；新 router `inventory.py` 用 SQLAlchemy `func.sum(case(...))` 按品类聚合（direction="in" 过滤，为未来出库留口）；admin 端平铺路由 + App.vue 菜单 + 手写 scoped CSS（全 tokens.css 变量）新页。

**Tech Stack:** FastAPI + SQLAlchemy 2 + Alembic（server）；Vue3 + vitest（admin）。

**Spec:** `docs/superpowers/specs/2026-11-25-waste-recycling-agent-design.md` L71（inventory_flows：入库=收货，V1 只记流水）、L23（V1 只有简单入库流水）。

**原型:** 无对应模块（有意差异，2026-12-08 用户裁定）。设计语言来源：`design-demos/dir-1-admin.html` + `admin/src/views/LedgerView.vue`（版式基板）。

## 范围裁定

1. **仅自动入库**：只在 POST /api/settlements 成功路径写 direction="in"；sales 不动，V1 无出库。
2. **库存页无原型**：视觉按 dir-1 语言推导，记入 UI_CONTRACT Project Facts。
3. **weight 可空 + quantity 可空**：按重品类存 weight、按件品类存 quantity，互 NULL。聚合响应两者恒返回（coalesce 0），前端按 pricing_type 选一显示。
4. **settlement_id FK**：入库可溯源到结算单/订单，对账需要；出库切片落地时入/出库可对平。
5. **聚合 API 含「最近入库」列表（上限 20 条）**：纯聚合数字不可审计，note 中订单号需要可查。
6. **库存页只列有入库流水的品类**（inner join），空态文案承接。
7. **菜单位置**：价目表之后、流水账之前；纯文字无图标（与现有五项一致）。

## 实施记录（2026-12-08）

- Task 1 迁移 `2f3002b828c2`：加 quantity/settlement_id、weight 改 nullable；down/up 往返验证。`commit 5ef336a`
- Task 2 结算自动入库：Settlement 提前构造+flush（在 409 显式 rollback 分支之后），OrderItem/InventoryFlow 同循环同 commit。测试覆盖 409×3+422 无残留流水。`commit ea06089`
- Task 3 `GET /api/inventory`：聚合 + recent 20；401 无 token。`commit d817c51`
- Task 4 库存页 InventoryView.vue：汇总三格（数量语义）/按大类分组表/最近入库/空态/失败重试；菜单+路由；vitest 4 用例。`commit d34627d`
- Task 5 治理：inventory-u1 yaml + qa/inventory/ 证据 + verify-orders.sh 库存段（本轮 order_no 锚定，幂等可重跑）+ CHANGELOG 0.8.0
- 对抗审查修复轮（codex ×3 镜头，详见 qa/inventory/visual-qa.md）：聚合 direction 过滤提前 + 删 CASE、downgrade 防护、结余单位数据驱动、recent 加品类名、重试 loading+catch、verify 复用 order_no、累计断言加强（SUM 防误改 MAX）、out-only 品类 500 修复

## Top 3 风险（已全部 mitigation 落地）

1. 409/422 残留流水 → Settlement 构造在 rollback 分支后 + 失败路径测试断言 count==0
2. verify 脚本幂等 → 本轮 order_no 锚定 recent，不断言绝对总量
3. 迁移往返 → 强制 downgrade -1 && upgrade head 验证
