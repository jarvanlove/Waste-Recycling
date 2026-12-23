# Visual QA Report: ledger-u1（0.25.0 增量：赊账与还款销账台账口径）

## Verdict
- Release: **Pass**
- 保留原三格汇总（今日收货支出/今日卖货收入/本月净额）不破坏既有口径，下方新增 5 格现金口径条与「赊账挂账 / 还款销账」流水类型筛选，对齐 Golden `a10.png`。

## Golden 对照（Golden a10）
| 区域 | Golden a10 | 0.25.0 实拍 | 结论 |
|---|---|---|---|
| 汇总口径 | 卖货、收购已付、挂账、还款、现金净结余分开列示 | 5 格现金口径条：本月卖货收入、收购已付（现金+微信）、本月赊账挂账（赭色，副标「挂账成本已记支出，未付现金」）、本月还款销账、现金净结余（松绿） | 一致 |
| 类型筛选与行标识 | 全部/收货/卖货/赊账/还款，挂账行「赊账未付」徽标，还款行「还款销账」`+¥` | 5 枚分段筛选按钮；挂账行赭色「赊账未付」徽标、还款行显示微信/现金还款且不计 income/expense；底部附口径说明 | 一致 |

## 实测证据
- 「还款销账」筛选：`repayTabAllRepayType=True`（返回行类型全部为「还款销账」，金额列 `+¥` 松绿）。
- 「赊账挂账」筛选：徽标数与行数一致 `{'badges': 5, 'rows': 5, 'match': True}`（全部带「赊账未付」）。
- 数字自洽：实测月卖货 `¥1,280.00`、收购已付 `¥235.63`、还款 `¥26.00` → 现金净结余 `¥1,070.37` = `1280 - 235.63 + 26`；赊账发生不虚增现金支出、还款不重复计收入或收购成本。
- 手机 390：`a10m-ledger-390.png` 筛选横排与双列口径卡均在 390 内，徽标字号修正后全页最小 12px。

## P0 / P1 / P2
- P0: None / P1: None / P2: None

## Evidence Reviewed
- `docs/design/qa/ledger-u1/a10-ledger-credit-repay-1440.png`
- `docs/design/qa/ledger-u1/a10b-ledger-repay-tab-1440.png`
- `docs/design/qa/ledger-u1/a10c-ledger-credit-tab-1440.png`
- `docs/design/qa/ledger-u1/a10m-ledger-390.png`

## Required Follow-up
- 无
