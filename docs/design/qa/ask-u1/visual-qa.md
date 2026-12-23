# Visual QA Report: ask-u1

## Verdict
- Release: **Pass**
- 对照方向：Approved Golden `design-demos/polish-v1/`（`dir-1-liubai-trust` baseline 不变），本次为 0.26.0 UX/密度/遮挡专项纠错（非改方向）
- 实拍环境：隔离临时库 `waste_recycling_verify_*` + 真实后端 API 播种（用完即 DROP）+ `qa/mp-harness` 页面运行时 + Chromium 375×812（Golden 视口）与 390×844 双尺寸

## 修复核对清单
- 底部输入栏加 `calc(20rpx + env(safe-area-inset-bottom))` 底垫，代入 34px 安全区后输入框与发送圆钮完整抬到 Home 横条上方，文字气泡/推荐 chips/报价草稿卡（纸板 ×12、约 ¥9.60、「带入清单去下单」主按钮）间距舒适不重叠。
- 页面保持 `100vh` flex 布局，输入栏固定在底部不被聊天内容推出屏幕。

## 固定视口与关键几何实测（Playwright）
| 场景 | 横向溢出元素数 | <12px 文字 | pageerror | 底栏主按钮中心命中自身 | 底部安全区关系（本地坐标 px） |
|---|---:|---:|---:|---|---|
| ask-375 | 0 | 0 | 0 | —（非固定底栏按钮） | 679 < 690（已避让 34px 代入安全区） |
| ask-390 | 0 | 0 | 0 | —（非固定底栏按钮） | 708 < 719（已避让 34px 代入安全区） |

> 安全区说明：桌面 Chromium 不会原生计算 `env(safe-area-inset-bottom)`（值为 0），本采集对非 tab 页在测试中显式代入 34px（真机 iOS WebView 由系统注入 `env(safe-area-inset-bottom)=34px`），验证 `.footer-bar` 的 `calc(20rpx + env(...))` 底部内边距能把按钮抬到 Home 横条上方；原生 tab 页（首页/订单/我的）WebView 位于原生 tabBar 上方，按钮与 tabBar 之间不叠 Home 横条。

## 打磨环（看截图 → 修 → 重拍）
1. 修前底部输入栏未留底部安全区，贴 Home 横条；修后加 `env(safe-area-inset-bottom)` 底垫，代入 34px 后输入框与发送钮完整位于安全区上方。
2. 修前报价草稿卡 mock 字段名误用 `draft_card` 导致卡片不显示；核对前端契约确认字段为 `reply.card` 后实拍草稿卡与「带入清单去下单」按钮均正常渲染。

## Evidence Reviewed
- Approved sources: `design-demos/polish-v1/mp.html` 与对应 `shots/final/m*.png`、`design-demos/direction-approved.md`
- 自动化测试：`miniprogram/scripts/test-*.mjs` 与 `check-structure.mjs` 共 19/19 通过（含更新后的选品计数/错误条断言）
