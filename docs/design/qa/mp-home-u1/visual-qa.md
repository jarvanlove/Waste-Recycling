# Visual QA Report: mp-home-u1

## Verdict
- Release: **Pass**
- 对照方向：Approved Golden `design-demos/polish-v1/`（`dir-1-liubai-trust` baseline 不变），本次为 0.26.0 UX/密度/遮挡专项纠错（非改方向）
- 实拍环境：隔离临时库 `waste_recycling_verify_*` + 真实后端 API 播种（用完即 DROP）+ `qa/mp-harness` 页面运行时 + Chromium 375×812（Golden 视口）与 390×844 双尺寸

## 修复核对清单
- 顶部 logo/品牌行、窄横幅、价格卡与卡片内边距紧凑化，首屏一屏内完整露出「问一问」「送到站信息」「上门收/送到站」双主按钮，不再只露半截送站卡。
- 6 个分类胶囊白底细描边、选中松绿实心，单行排列右缘留白充足（不贴卡片右缘），选中描边与胶囊底色层次分明。
- 站点地址为空（本机配置清空地址场景）时不再渲染空括号「（）」，只显示营业时间；地址有值时正常显示。

## 固定视口与关键几何实测（Playwright）
| 场景 | 横向溢出元素数 | <12px 文字 | pageerror | 底栏主按钮中心命中自身 | 底部安全区关系（本地坐标 px） |
|---|---:|---:|---:|---|---|
| home-375 | 0 | 0 | 0 | True | 原生 tab 页（WebView 位于原生 tabBar 上方，无 Home 横条重叠） |
| home-390 | 0 | 0 | 0 | True | 原生 tab 页（WebView 位于原生 tabBar 上方，无 Home 横条重叠） |

> 安全区说明：桌面 Chromium 不会原生计算 `env(safe-area-inset-bottom)`（值为 0），本采集对非 tab 页在测试中显式代入 34px（真机 iOS WebView 由系统注入 `env(safe-area-inset-bottom)=34px`），验证 `.footer-bar` 的 `calc(20rpx + env(...))` 底部内边距能把按钮抬到 Home 横条上方；原生 tab 页（首页/订单/我的）WebView 位于原生 tabBar 上方，按钮与 tabBar 之间不叠 Home 横条。

## 打磨环（看截图 → 修 → 重拍）
1. 首轮走查（修前）首页高度约 1.16 屏、送站卡被底栏截断、6 胶囊贴右缘；修后压缩头图与卡片间距，375 与 390 下首屏完整露出 6 胶囊 + 送站双按钮。
2. 修前本机站点地址清空时卡片出现「（）」空括号；修后 `.st-addr` 在无地址时只显示营业时间。

## Evidence Reviewed
- Approved sources: `design-demos/polish-v1/mp.html` 与对应 `shots/final/m*.png`、`design-demos/direction-approved.md`
- 自动化测试：`miniprogram/scripts/test-*.mjs` 与 `check-structure.mjs` 共 19/19 通过（含更新后的选品计数/错误条断言）
