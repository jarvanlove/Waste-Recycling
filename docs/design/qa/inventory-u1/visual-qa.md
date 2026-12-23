# Visual QA Report: inventory-u1（0.25.0 增量：混装暂存批次与拆包分拣）

## Verdict
- Release: **Pass**
- 在既有库存汇总与品类库存表上方新增「混装暂存批次」区块与右侧 470px「拆包分拣」抽屉，对齐 Golden `a8.png`（`a8.png` 原画的抽屉版式与三格统计、品类行、松绿汇总框、底部双按钮均对应落地）。

## Golden 对照（Golden a8）
| 区域 | Golden a8 | 0.25.0 实拍 | 结论 |
|---|---|---|---|
| 混装批次卡 | 批次号、状态、金额、进度条、剩余可拆、拆包按钮 | 每批显示一口价金额、分拣中/已完结徽标、赊账徽标、进度条与「已拆 X / 总重 Y · 剩余 Z kg」；进行中可拆、已完结禁用按钮 | 一致 |
| 拆包抽屉 | 三格统计（收购总重/已拆/剩余可拆）、品类行+「将从混装暂存扣减」小字、再添加一行、汇总框、取消/确认 | 逐元素一致；支持多行品类合并提交、历史拆包记录列表 | 一致 |

## 实测业务与守恒证据
- 键盘选品类：自绘 listbox 聚焦首项后 `ArrowDown` 两次 + `Enter` 实测选中「书本杂志」。
- 超拆拦截：剩余 8kg 输入 `99` 时确认按钮禁用（`sortOverDrawDisabled=True`）。
- 库存净重守恒：拆出 5kg（无损耗）前后在库总重 `142.83 kg` → `142.83 kg`（严格相等 `True`）。
- 尾差完结：再拆 2.7kg 后剩余 0.30kg（≤0.5kg）出现「尾差 0.30 kg 按分拣损耗完结批次」勾选项，勾选提交后批次结批（`批次 MB20261223-0001 已完成拆包分拣并结批`），损耗出库使总重精确减少 0.30kg 至 `142.53 kg`（无幽灵暂存库存，已拆与损耗在批次内明示）。

## P0 / P1 / P2
- P0: None / P1: None / P2: None

## Evidence Reviewed
- `docs/design/qa/inventory-u1/a8a-inventory-batches-1440.png`
- `docs/design/qa/inventory-u1/a8b-sort-drawer-1440.png`
- `docs/design/qa/inventory-u1/a8c-sort-loss-close-1440.png`
- `docs/design/qa/inventory-u1/a8d-inventory-after-sort.png`
- `docs/design/qa/inventory-u1/a8m-batches-390.png`
- `docs/design/qa/inventory-u1/a8m2-sort-drawer-390.png`

## Required Follow-up
- 无
