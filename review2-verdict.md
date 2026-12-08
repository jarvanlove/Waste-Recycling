# 0.11.0 对抗审查合成判定（codex ×3：skeptic / architect / minimalist，rc=0 无超时）

## Intent

卖货登记扩展为「卖货即出库」（可选品类，超结余 422，净结余聚合）+ 结算幂等键（全局唯一，重放优先），管理端 UI 全自绘（禁原生控件铁律）。

## Verdict: CONTESTED → 修复后通过

三镜头共识 3 项 high（并发重试 500/409、LAN HTTP 下 desk 初始化崩溃、改单重试账实不符），另有单镜头 high 与 high 实质等价（architect#2 / minimalist#2 = skeptic#4）。无「意图错误」级反对；全部 high 可在本轮修复。

## Findings（去重后按严重度）

1. **[high] 散客并发重试 500** — `db.flush()`（settlements.py:105）在 try（:125）之外，唯一键冲突在 flush 即抛出，重放兜底够不到。S1/A1/M1。修复：flush 纳入 try。
2. **[high] 上门单并发重试 409** — winner 在 key 预查后提交时，重试方读到 `done` 或条件更新 0 行，两条 409 路径都不复查 key。S2/A1/M1。修复：两条 409 前先按 key 重放查询。
3. **[high] desk 在 LAN HTTP 原点初始化崩溃** — `crypto.randomUUID()` 仅安全上下文可用，DEPLOYMENT 文档的 `http://192.168.1.10` 直接抛错。S3/A3/M3。修复：`getRandomValues` 兜底。
4. **[high] 改单后同键重试显示旧回执** — 首请求已提交、响应丢失，操作员改单后用同键重试，服务端重放旧结算，UI 显示「已入账」但库存记的是旧明细。S4/A2/M2。修复：结果未明（无响应错误）时锁定账单，只允许原样重试或再开一单。
5. **[medium] 无关 IntegrityError 被误重放** — catch 只按 key 存在判定，应限定 SQLSTATE 23505 + 约束名 `uq_settlements_idempotency_key`。S5。修复：接受。
6. **[medium] 带计量不带品类静默只记收入** — `weight/quantity` 无 `category_id` 时 200 成功但不减库存。S7/A7/M7。修复：schema 422。
7. **[medium] 品类加载失败缓存 [] 不再重试且无提示** — S8/M5。修复：错误态可重试 + 弹窗内提示。
8. **[medium] 自绘下拉 Tab+Enter 选非聚焦项** — focus 移动不更新 saleCatIndex。M6。修复：按 e.target 判定选项。
9. **[medium] 「最近变动」列渲染 last_in_at** — 出库后时间陈旧，与「最近流水」feed 语义混淆。S10/A8/M4。修复：列名回「最近入库」，feed 保留「最近流水」。
10. **[low] key 含 NUL → 500 DataError** — S11。修复：validator 422（镜像品类名 NUL 拒绝模式）。
11. **[low] 单元件净额聚合与入库时间戳无测试** — S12。修复：补测试（入库 3 台 weight=NULL，卖 1，净 2 台 / 0.00 kg / 原入库时间）。
12. **[low] 390px 截图证据不足** — 未覆盖选中品类态与出库行可读性。M9。修复：重拍。
13. **[low] 措辞** — 「只记流水」与库存页「流水」歧义；挂品类时按钮应显示「入账并出库」。M10。修复：接受。

## 驳回（登记不修）

- **改计价方式使存量搁浅**（S6/A4）：0.9.0 既有行为，非本切片引入；余额计算统一重构列入后续切片（TASKS/wiki 登记）。
- **sale↔flow 无 sale_id FK**（A5）：对账加固项，需新迁移；本切片 flow.note 已含「卖货出库 · 摘要」。登记后续。
- **卖货响应丢失重试重复扣减**（A6）：与结余竞速（S9 已判低并发容忍）同类；卖货幂等键列入后续切片，CHANGELOG 登记接受风险。
- **key 保留原文不 strip**（M8）：strip 是有意行为（重试健壮性），「a 」与「a」互为重放别名属预期。
- **售罄品类仍计在库品类/结余格空白**（S10 附带）：打磨项，登记后续。

## What Went Well

- 幂等 key 检查置于订单状态校验之前——重试从 409 变为成功重放，被三镜头一致认可。
- 净结余聚合保留 HAVING last_in 非 NULL 守卫，0.8.0 的 500 回归防线未被破坏。
- 自绘下拉键盘可达性（方向键/Esc/focusout）获 minimalist 认可，仅 Tab 聚焦一处缺陷。

## Lead Judgment

全部 high（1-4）accept；medium（5-9）accept；low（10-13）accept；驳回项 5 个已注明理由并登记后续。修复后需回归 pytest + vitest + verify-orders.sh，并重拍 ledger/inventory 截图（措辞与列名变更）。
