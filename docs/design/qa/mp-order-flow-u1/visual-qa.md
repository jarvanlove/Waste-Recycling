# Visual QA Report: mp-order-flow-u1

## Verdict
- Release: **Pass**
- 对照方向：Approved Golden `design-demos/polish-v1/`（`dir-1-liubai-trust` baseline 不变），本次为 0.26.0 UX/密度/遮挡专项纠错（非改方向）
- 实拍环境：隔离临时库 `waste_recycling_verify_*` + 真实后端 API 播种（用完即 DROP）+ `qa/mp-harness` 页面运行时 + Chromium 375×812（Golden 视口）与 390×844 双尺寸

## 修复核对清单
- **卖废品选品**：「全部」tab 下按大类插入浅灰底分组标题（本次实测分组标题数 5，切换单一大类 tab 不显示分组头）；只勾选未填估重的品类计入已选数并在已选胶囊显示「待填」（实测 `pickedCount=2` 对应标签 `['纸板 12.5kg', '塑料瓶 待填']`），点下一步精准提示「请填写「xx」的估重」而非笼统计数。分类胶囊自动折行不裁右侧。
- **单一内联错误条**：删除顶部大红 `.err-banner` 与字段下重复红字及 Toast 叠加，错误统一在底栏上方显示浅红圆角条（`role="alert"`、带 × 关闭，实测错误条数 1、旧顶部大红卡数 0），备注框完整可见不被顶走。第一步缺估重与第二步缺详细地址分别实测截图为 `026-sell-step1-qty-error-375.png` 与 `026-sell-booking-error-375.png`。
- **订单列表**：四个状态 tab 文案统一不带不对称角标；已取消卡片改为白底圆角阴影卡（不再是孤立扁灰条）。
- **订单详情**：底部固定栏加 `env(safe-area-inset-bottom)` 底垫，按钮完全位于 Home 横条上方（`elementFromPoint` 实测命中按钮自身）；`receipt-canvas` 改 `fixed` + `opacity:0` 避免原生组件负坐标离屏穿透；已完成 hero 合并单行「结算 时间 · 按当日价目结算」；已取消底栏改为「联系站长 / 再卖一单」替代误导性的「联系站长改期」，进行中可取消态保持合理按钮组合；卡片与核销码紧凑化。

## 固定视口与关键几何实测（Playwright）
| 场景 | 横向溢出元素数 | <12px 文字 | pageerror | 底栏主按钮中心命中自身 | 底部安全区关系（本地坐标 px） |
|---|---:|---:|---:|---|---|
| orders-375 | 0 | 0 | 0 | —（非固定底栏按钮） | 原生 tab 页（WebView 位于原生 tabBar 上方，无 Home 横条重叠） |
| orders-390 | 0 | 0 | 0 | —（非固定底栏按钮） | 原生 tab 页（WebView 位于原生 tabBar 上方，无 Home 横条重叠） |
| sell-pick-375 | 0 | 0 | 0 | True | 680 < 690（已避让 34px 代入安全区） |
| sell-pick-390 | 0 | 0 | 0 | True | 709 < 719（已避让 34px 代入安全区） |
| sell-booking-error-375 | 0 | 0 | 0 | True | 680 < 690（已避让 34px 代入安全区） |
| sell-booking-error-390 | 0 | 0 | 0 | True | 709 < 719（已避让 34px 代入安全区） |
| detail-done-375 | 0 | 0 | 0 | True | 680 < 690（已避让 34px 代入安全区） |
| detail-done-390 | 0 | 0 | 0 | True | 709 < 719（已避让 34px 代入安全区） |
| detail-accepted-375 | 0 | 0 | 0 | —（非固定底栏按钮） | 680 < 690（已避让 34px 代入安全区） |
| detail-accepted-390 | 0 | 0 | 0 | —（非固定底栏按钮） | 709 < 719（已避让 34px 代入安全区） |
| detail-cancelled-375 | 0 | 0 | 0 | True | 680 < 690（已避让 34px 代入安全区） |
| detail-cancelled-390 | 0 | 0 | 0 | True | 709 < 719（已避让 34px 代入安全区） |

> 安全区说明：桌面 Chromium 不会原生计算 `env(safe-area-inset-bottom)`（值为 0），本采集对非 tab 页在测试中显式代入 34px（真机 iOS WebView 由系统注入 `env(safe-area-inset-bottom)=34px`），验证 `.footer-bar` 的 `calc(20rpx + env(...))` 底部内边距能把按钮抬到 Home 横条上方；原生 tab 页（首页/订单/我的）WebView 位于原生 tabBar 上方，按钮与 tabBar 之间不叠 Home 横条。

## 打磨环（看截图 → 修 → 重拍）
1. 第 1 轮发现卖废品底栏错误条 × 关闭钮视觉盒热区偏小，用 `::after` 外扩隐形热区至约 88×88rpx 后重拍。
2. 修前下单校验同时弹顶部大红卡 + 字段红字 + Toast 三处且自动滚动把错误条甩出屏幕；修后统一为底栏上方单一 `role=alert` 可关闭内联条 + 字段红框，不自动滚动不弹 toast。
3. 修前非 tab 页底栏按钮在 Home 横条处被擦碰；修后统一加 `env(safe-area-inset-bottom)` 底垫，代入 34px 后底栏子控件底边 680px < Home 顶 690px。
4. 修前订单详情已完成 hero 折两行、已取消页底栏写误导性「联系站长改期」、`receipt-canvas` 原生负坐标穿透；修后分别改单行 hero、「再卖一单」`goSellAgain()`、canvas 改 `position:fixed;opacity:0;pointer-events:none` 不再穿透。
5. 修前卖废品品类多枚胶囊单行不换行溢出、未填估重计入已选、报错文案笼统；修后 `.pill-row` 允许折行、勾选与「待填」计数分开、提示精确到具体品类（「请填写「xx」的估重」）。

## Evidence Reviewed
- Approved sources: `design-demos/polish-v1/mp.html` 与对应 `shots/final/m*.png`、`design-demos/direction-approved.md`
- 自动化测试：`miniprogram/scripts/test-*.mjs` 与 `check-structure.mjs` 共 19/19 通过（含更新后的选品计数/错误条断言）
