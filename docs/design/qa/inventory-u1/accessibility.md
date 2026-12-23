# Accessibility Report: inventory-u1（0.25.0 混装批次与拆包）

| 视口/区块 | scrollWidth / innerWidth | select/number/search | <12px 可见文字 |
|---|---|---:|---:|
| 1440 混装批次列表 | 1440 / 1440 | 0/0/0 | 0 |
| 1440 拆包抽屉 | 1440 / 1440 | 0/0/0 | 0 |
| 390 混装批次列表 | 390 / 390 | 0/0/0 | 0 |
| 390 拆包抽屉 | 390 / 390 | 0/0/0 | 0 |

- 拆包抽屉 `role="dialog" aria-modal="true" aria-label="拆包分拣"`，Esc 实测关闭（`mobileSortDrawerEscCloses=True`）。
- 品类选择器为自绘 `role="listbox"` / `role="option"`，键盘 ArrowUp/ArrowDown/Enter/Escape 全程可达；尾差勾选为 `role="checkbox" aria-checked`；重量输入 `inputmode="decimal"` 无原生 spinner；超拆/尾差超限以 `role="alert"` 内联报错。

## 原生控件与字号扫描（Playwright 真实 DOM 遍历）
- 全部实测页面 `select` / `input[type=number]` / `input[type=search]` 计数均为 **0 / 0 / 0**（品类下拉、模式切换、支付方式均为自绘 `<button>` + ARIA 角色）。
- 全部实测页面可见叶子文本 **<12px 数量为 0**（12px 仅用于徽标与辅助说明，正文/输入/按钮 ≥13px，主输入数字 24px 以上）。

## 色彩对比度
| 色板组合 | 实测对比度 | WCAG AA（正文 4.5:1） |
|---|---:|---|
| 松绿实心 `#2F5D3A` 底 + 白字按钮 | 7.64:1 | 通过 |
| 松绿文字 `#2F5D3A` 于浅绿底 `#EDF3EE` | 6.79:1 | 通过 |
| 正文墨色 `#1A1A18` 于纸白 `#FAFAF7` | 16.67:1 | 通过 |
| 次要文字 `#4A4842`（--ink-2）于纸白 `#FAFAF7` | 8.74:1 | 通过 |
| 辅助文字 `#6B6962`（--ink-3）于纸白 `#FAFAF7` / 白 `#FFFFFF` | 5.25:1 / 5.49:1 | 通过 |
| 赭石 `#86651D` 于浅赭底 `#FAF4E3`（欠款/赊账挂账/尾差框） | 4.91:1 | 通过 |
| 危险红 `#A8372B` 于浅红底 `#FBF0EE`（超额/超拆报错） | 5.79:1 | 通过 |

## 键盘与可访问性
- 所有可点击控件均为原生 `<button>` 或可聚焦 `<input>`，Tab 可达，`:focus-visible` / `:focus-within` 松绿描边清晰。
- 弹层与提示具备 ARIA 语义：报错条 `role="alert"`、成功状态条 `role="status"`、拆包抽屉 `role="dialog" aria-modal="true"`。
- 桌面与手机双上下文全程 `pageerror` 捕获均为 **0**（桌面 0、手机 0）。
- 隔离临时库演练后已销毁，开发库业务表计数跑前跑后完全一致。

## 打磨环记录（看截图 → 修 → 重截）
1. 第 1 轮发现手机 `/credits` 因 `.repay-input-box` 内 `<input>` 固有宽度撑出横向溢出（iw=492），修复 `flex-basis`/`min-width` 后重截 sw=iw=390。
2. 第 1 轮发现手机流水 `赊账未付` 徽标在 390 断点降为 11px，修正为 12px 后 `tinyTextUnder12` 归零。
3. 第 1 轮发现小票零抹零显示 `-¥0.00` 与挂账回执写「实付」歧义，已改为零优惠不显示该行、赊账回执显示「挂账」。
