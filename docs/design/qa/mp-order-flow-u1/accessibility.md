# mp-order-flow-u1 无障碍与布局实测报告

## 实测方法

在 Playwright Chromium（375×812，`device_scale_factor=1`）渲染真实 WXML/WXSS/JS 后，遍历 `#screen-body` 内所有可见元素（`display/visibility/尺寸` 过滤）：

- 最小字号：只统计直接包含非空文本节点的元素的计算 `font-size`（px，rpx×0.5）。
- 横向溢出：读取 `#screen-body.scrollWidth` 与 `clientWidth`（375）比较。
- 触控尺寸：测量交互类元素（`.btn, .icon-btn, .step-btn, .seg-item, .q-chip, .edit-chip, .add-btn, .paste-btn, .call-btn, .send-btn, .next-btn`）实际包围盒宽高。
- 原始逐页 JSON：`docs/design/qa/harness-metrics.json`（由 `qa/mp-harness/capture.py` 自动产出）。

## 逐截图实测数据

| 截图 | scrollWidth (px) | 最小可见字号 (px) | <12px 文本元素数 | 受测控件最小高度 (px) | <24px 控件数 |
|---|---:|---:|---:|---:|---:|
| `m2-sell-pick.png` | 375 | 12 | 0 | 44 | 0 |
| `m3-sell-booking.png` | 375 | 12 | 0 | 48 | 0 |
| `m4-sell-phone-error.png` | 375 | 12 | 0 | 48 | 0 |
| `m3b-sell-station.png` | 375 | 12 | 0 | 44 | 0 |
| `m6-orders-list.png` | 375 | 12 | 0 | 44 | 0 |
| `m6b-orders-empty.png` | 375 | 13 | 0 | 44 | 0 |
| `m7-order-detail-accepted.png` | 375 | 12 | 0 | 44 | 0 |
| `m8-order-detail-done.png` | 375 | 12 | 0 | 48 | 0 |
| `m8b-receipt-preview.png` | 375 | 12 | 0 | 48 | 0 |

补充：`.btn` 实际最小高度以各自 class 汇总为准（部分行内小按钮宽 44px、高 44px 时 minTouchH 即 44）；所有截图 `scrollWidth === 375`，**零横向溢出**；所有页面 **0 个 <12px 可见文本元素**。

## WCAG 对比度计算（sRGB 相对亮度公式）

| 前景 / 背景 | 用途 | 对比度 | WCAG AA（正文 4.5:1） |
|---|---|---:|---|
| `#1A1A18` / `#FAFAF7` | 主墨色正文 / 纸白页底 | 16.67:1 | 通过（AAA） |
| `#4A4842` / `#FAFAF7` | 次级正文 `ink-2` | 8.74:1 | 通过（AAA） |
| `#6B6962` / `#FAFAF7` | 辅助说明 `ink-3`（最小 24rpx） | 5.25:1 | 通过 |
| `#6B6962` / `#FFFFFF` | 卡片内辅助说明 | 5.49:1 | 通过 |
| `#6B6962` / `#F6F6F2` | 浅底内卡 `/kg` 单位与说明 | 5.07:1 | 通过 |
| `#2F5D3A` / `#FAFAF7` | 松绿强调字 / 页底 | 7.31:1 | 通过（AAA） |
| `#2F5D3A` / `#EDF3EE` | 徽标/次按钮字 / 松绿浅底 | 6.79:1 | 通过 |
| `#FFFFFF` / `#2F5D3A` | 实底徽标与选中胶囊白字 | 7.64:1 | 通过 |
| `#FFFFFF` / `#396F47`（渐变顶） | 松绿渐变主按钮白字最浅处 | 5.93:1 | 通过 |
| `#FFFFFF` / `#285332`（渐变底） | 松绿渐变主按钮白字最深处 | 8.85:1 | 通过 |
| `#A8372B` / `#FAFAF7` | 危险/报错红字 / 纸白底 | 6.19:1 | 通过 |
| `#A8372B` / `#FBF0EE` | 错误卡内红字 / 错误浅底 | 5.79:1 | 通过 |
| `#86651D` / `#FAF4E3` | 抹零赭黄字 / 浅黄底 | 4.91:1 | 通过 |

注：已过不可约时段盒（`.slot-off`）与未进行时间轴节点属于不可用/未激活状态（`opacity: 0.65` 或 `muted`），按 WCAG 1.4.3 非激活组件豁免条款处理，且仍可辨认。

## 本页触控与交互补充

本任务受测页面 `.seg-item` 44px、`.step-btn` 46px、底部主/次按钮 48px、拨打按钮 44px；所有页面实测最小可见字号 12px，无 <12px 文本；错误红 `#A8372B` 在纸白底对比 6.19:1、在错误浅底 `#FBF0EE` 上 5.79:1。

## 触控反馈与键盘/辅助

- 所有主/次按钮、自绘勾选行、胶囊与图标按钮均有 `:active`（透明度 0.86 / 浅底加深）即时按压反馈；`transition` 仅 80–100ms，不干扰操作。
- 图标全部为纯手写内联 SVG（`utils/icons.js` dataURI），不使用第三方图标库、不使用 emoji 充当功能图标；信息性 emoji 零使用。
- 登录错误、表单校验错误均提供持久文本说明（不只靠颜色传达），手机号输入 `type="number"`（数字键盘），重量输入 `type="digit"`（小数键盘）。
