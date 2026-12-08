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
| 最近入库段：note（R… 结算入库）+ 量·时间（今天 HH:mm） | 上限 20 条；时间格式与流水账一致 | ✅ |
| 空态：暂无入库记录，结算成功后自动入库 | 单句 ink-soft 居中留白 | ✅ |
| 失败态：库存加载失败，请重试 + 重试按钮（reloadSeq 防旧响应盖新） | 沿用 LedgerView 错误模式 | ✅ |

## 有意差异汇总
1. 无原型模块：dir-1-admin 五模块（看板/结算台/价目/流水账/设置）无库存页，版式由 dir-1 语言 + LedgerView 块推导（2026-12-08 用户裁定）
2. 菜单「库存」位于价目表后、流水账前（货品维度相邻）；菜单纯文字无图标，与现有五项一致
3. 汇总三格为数量（品类/总重/总件）而非金额——库存页语义是"有多少货"不是"多少钱"
4. 新页样式全部使用 tokens.css 变量（含新增 --error token 归并既有 #8a3b2e），不新增 ad hoc hex（UI_CONTRACT Implementation Boundaries）
5. 截图数据为开发库真实数据（verify 脚本回环产生的入库流水），非布局问题
