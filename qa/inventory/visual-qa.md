# Visual QA — 库存（2026-12-08）

无高保真原型基线（有意差异，见 UI_CONTRACT Project Facts）。对照源 = dir-1-admin 设计语言
（模块头/衬线大数字/hairline 分割/墨绿点缀，design-demos/dir-1-admin.html）+ LedgerView 既有版式块。
实现截图为真实后端数据（uvicorn 8000 + vite 5173 + Playwright 1440×900）。

## 库存页（impl-inventory.png）

| 推导区块 | 实现 | 结论 |
|---|---|---|
| 模块头：库存 + 日期注（dir-1 模块头节奏，同 LedgerView） | 一致 | ✅ |
| 汇总三格：在库品类 N / 在库总重 X.XX kg（衬线 34px）/ 在库总件 N 台（墨绿） | 数量语义替代流水账的金额语义；hairline 分割、衬线 tabular 与 dir-1 语言一致 | ✅ 推导 |
| 品类表三列：品类 / 结余（衬线右对齐 130px）/ 最近入库（ink-soft 右对齐） | 列宽与衬线处理沿用 LedgerView 的 cAmt/cMethod 节奏 | ✅ 推导 |
| 按大类分组：大类名一行（ink-soft、0.25em 字距、hairline） | dir-1 分组标题语言（同 DeskView 品类组标题） | ✅ 推导 |
| 结余单位：按重 → "5.80 kg"；按件 → "N 台"（衬线） | 计价方式驱动单位；按件行绝不显示 "0.00 kg"（vitest 断言） | ✅ |
| 最近入库段：品类名 · note（R… 结算入库）+ 量·时间（今天 HH:mm） | 上限 20 条；同单多品类靠品类名区分（对抗审查修复）；时间格式与流水账一致 | ✅ |
| 空态：暂无入库记录，结算成功后自动入库 | 单句 ink-soft 居中留白 | ✅ |
| 失败态：库存加载失败，请重试 + 重试按钮（reloadSeq 防旧响应盖新） | 沿用 LedgerView 错误模式 | ✅ |

## 有意差异汇总
1. 无原型模块：dir-1-admin 五模块（看板/结算台/价目/流水账/设置）无库存页，版式由 dir-1 语言 + LedgerView 块推导（2026-12-08 用户裁定）
2. 菜单「库存」位于价目表后、流水账前（货品维度相邻）；菜单纯文字无图标，与现有六项一致
3. 汇总三格为数量（品类/总重/总件）而非金额——库存页语义是"有多少货"不是"多少钱"
4. 新页样式全部使用 tokens.css 变量（含新增 --error token 归并既有 #8a3b2e），不新增 ad hoc hex（UI_CONTRACT Implementation Boundaries）
5. 截图数据为开发库真实数据（verify 脚本回环产生的入库流水），非布局问题

## 对抗审查修复轮（2026-12-08，codex ×3 镜头）
- 结余单位改为按流水数据驱动（quantity>0 → 台，否则 kg）：seed 可原地改 pricing_type，品类改型后历史计量不再被隐藏
- 聚合 WHERE direction="in" 提前到分组前：仅出库流水的品类不再进组（last_in_at NULL 曾致 500），三个 CASE 表达式随之删除
- 最近入库行加品类名前缀：同单多品类（同 note/同量/同刻）不再无法区分
- 重试按钮 loading 禁重点 + 失败 catch 到 errorMsg（原 @click="reload" 无失败处理）
- verify 脚本库存段复用散客开单的 order_no，不再重复 POST 同一 1.5kg 结算
- 迁移 downgrade 加防护：存在 weight=NULL 行时明确报错而非迁移中途失败
- 已知接受：结算重试幂等（响应丢失重试会重复入账，幂等键留 V2）；READ COMMITTED 两查询快照差（只读看板下次加载自愈）；naive 时间戳无时区（全站既有惯例）；390px 视口（桌面站长端，沿用前切片 QA 口径）

## 0.11.0 更新（2026-12-08）：净结余 + 最近流水双向

| 项 | 实现 | 结论 |
|---|---|---|
| 聚合语义：结余 = 入库 − 出库（CASE 净额，汇总三格同口径） | impl-recent-flows.png：纸板 46.10 kg = 累计入库 − 两笔出库 | ✅ |
| 「最近入库」段更名「最近流水」，行首方向标：入库（ink-soft 细框）/ 出库（--error 红框） | 截图第 1、4 行为出库标 | ✅ |
| 表头列保留「最近入库」（last_in_at 只反映入库时刻；「最近变动」命名曾致出库后时间看起来陈旧，0.11.0 审查修复回退） | 截图品类表头 | ⚠️ 语义澄清非偏差 |
| HAVING 守卫：纯出库品类不进聚合（last_in_at NULL 曾致 500，0.8.0 修复的回归守卫保留） | pytest test_inventory_outbound_only_category_excluded_from_items_but_shown_in_recent | ✅ |
| 390px 视口 | impl-recent-flows-390.png（出库行可读：方向标/摘要/量·时间；桌面站长端沿用前切片 QA 口径） | ✅ |

有意差异新增：出库方向标用 --error 红色（存量 token，非新增 hex）——库存语境里「出去」需要与入库区分，红=离开为 dir-1 语境内推导，非警示含义。

## 0.18.0 更新（2026-12-11）：出入库流水筛选与分页

| 项 | 实现 | 结论 |
|---|---|---|
| 「最近流水」段升级为「出入库流水」，支持全量翻页与按品类 + 方向筛选 | impl-flow-filter.png（纸板 + 出库，46 条 / 3 页） | ⚠️ 有意差异（沿用无原型推导口径） |
| 品类自绘 listbox（全部品类 + 叶子品类，button + role=listbox/option，方向键/Enter/Esc/focusout） | impl-flow-filter-open.png（展开态；面板在文档流内展开，不遮挡流水行文字） | ✅ 复用 LedgerView 卖货弹窗下拉语言 |
| 方向分段按钮（全部/入库/出库）+ 分页脚（共 N 条 / 上一页 / 第 X / Y 页 / 下一页，边界禁用） | impl-flow-filter.png；筛选后品类结余表与汇总三格保持全量净结余不变 | ✅ |
| 筛选空态「暂无符合条件的流水」 | vitest 覆盖 | ✅ |
| 390px 视口 | impl-flow-filter-390.png：桌面站长端固定侧栏外壳限制同前 | ⚠️ 已知限制 |
