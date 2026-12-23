# Visual QA Report: mine-u1

## Verdict
- Release: **Pass**
- 对照方向：Approved Golden `design-demos/polish-v1/`（`dir-1-liubai-trust` baseline 不变），本次为 0.26.0 UX/密度/遮挡专项纠错（非改方向）
- 实拍环境：隔离临时库 `waste_recycling_verify_*` + 真实后端 API 播种（用完即 DROP）+ `qa/mp-harness` 页面运行时 + Chromium 375×812（Golden 视口）与 390×844 双尺寸

## 修复核对清单
- 0 欠款时不再显示绿色 `¥0.00` 假余额，只保留「我的欠款 / 暂无未结欠款」+ 右侧「往来明细 ›」单行入口（`wx:if="{{credit.hasDebt}}"` 控制金额显隐，已由 `test-mine-page` 等 mjs 测试覆盖）。
- 有欠款时金额与「往来明细/收起明细 ›」同排右对齐，金额间距调为 20rpx；展开后浅线分隔的往来流水清晰可读（实测有欠款 ¥31.50 正常展示与展开）。
- 资料卡、站点卡、地址卡内边距收紧，地址为空不渲染空行括号。

## 固定视口与关键几何实测（Playwright）
| 场景 | 横向溢出元素数 | <12px 文字 | pageerror | 底栏主按钮中心命中自身 | 底部安全区关系（本地坐标 px） |
|---|---:|---:|---:|---|---|
| mine-debt-375 | 0 | 0 | 0 | —（非固定底栏按钮） | 原生 tab 页（WebView 位于原生 tabBar 上方，无 Home 横条重叠） |
| mine-debt-390 | 0 | 0 | 0 | —（非固定底栏按钮） | 原生 tab 页（WebView 位于原生 tabBar 上方，无 Home 横条重叠） |

> 安全区说明：桌面 Chromium 不会原生计算 `env(safe-area-inset-bottom)`（值为 0），本采集对非 tab 页在测试中显式代入 34px（真机 iOS WebView 由系统注入 `env(safe-area-inset-bottom)=34px`），验证 `.footer-bar` 的 `calc(20rpx + env(...))` 底部内边距能把按钮抬到 Home 横条上方；原生 tab 页（首页/订单/我的）WebView 位于原生 tabBar 上方，按钮与 tabBar 之间不叠 Home 横条。

## 打磨环（看截图 → 修 → 重拍）
1. 第 1 轮发现「我的」展开欠款后金额与「收起明细 ›」间距偏紧（14rpx），调宽至 20rpx 后重拍核对。
2. 修前 0 欠款也显示绿色 `¥0.00` 像有余额；修后仅 `hasDebt` 时显示赭色欠款金额，0 欠款只显示「暂无未结欠款」。

## Evidence Reviewed
- Approved sources: `design-demos/polish-v1/mp.html` 与对应 `shots/final/m*.png`、`design-demos/direction-approved.md`
- 自动化测试：`miniprogram/scripts/test-*.mjs` 与 `check-structure.mjs` 共 19/19 通过（含更新后的选品计数/错误条断言）
