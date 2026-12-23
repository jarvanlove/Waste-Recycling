# Visual QA Report: admin-login-u1（0.24.0 密码登录与准入守卫）

## Verdict
- Release: **Pass**
- 环境：隔离临时 PostgreSQL 库 + uvicorn 真实后端 + `admin/dist` 生产构建产物，Playwright Chromium 实拍，0 pageerror。
- Reviewed viewports: 1440×900（桌面）与 390×844（手机）。

## Golden 对照（Approved Golden: `design-demos/polish-v1/admin.html` 屏 a1，`shots/final/a1.png`）
| 项 | Golden a1 | 0.24.0 实拍 | 结论 |
|---|---|---|---|
| 左栏品牌与站点名 | 松绿圆角「仓」标 + 「仓笑」+ 副标「站长工作台　经营管理后台」 | 一致，站点名动态读 `/api/site`，缺省回退「仓笑」 | 一致 |
| 站点照片卡 | 纸箱回收主图 + 底部白字「明码实价每一天　记账清楚每一笔」 | 同一素材 `hero.jpg`、同一句标语、圆角 20px | 一致 |
| 地址与营业时间行 | 定位图标 + 地址；时钟图标 + 「营业时间 周一至周日 8:30–19:30」 | 一致（第二轮精修补上「营业时间」前缀） | 一致 |
| 右侧登录卡 | 白底圆角卡、「密码登录」、登录密码输入 + 眼睛切换 + 「登录状态保持 12 小时 / 连续输错将临时锁定」 | 逐元素对齐；补真错密码常驻红字状态卡 `role="alert"`（Golden 未画错误态，文案直接采用后端 401 detail「密码错误，请重新输入」） | 一致 |
| 390 手机态 | —（Golden 未单列登录手机屏，原则延续纸感） | 左侧横幅收起为简洁「仓 · 仓笑 · 站长工作台」头部，卡片居中，无横向溢出 | 合理移动适配 |

## P0 / P1 / P2
- P0: None / P1: None / P2: None

## 关键交互实测（来自 admin-harness-result.json）
- 未登录访问 `/orders` 自动跳 `/login?redirect=/orders`：True
- 错密码真实 401 常驻错误文案：`密码错误，请重新输入`
- 密码眼睛切换 type 为 text：True
- 登录成功 sessionStorage 写入 `admin_session` 并跳回 `/orders`：True / True
- 退出登录二次确认（「再想想 / 确认退出」）→ 清 session 回 `/login`：True

## Evidence Reviewed
- Approved design sources: `design-demos/polish-v1/admin.html`, `design-demos/polish-v1/shots/final/a1.png`, `design-demos/direction-approved.md`
- Browser screenshots:
  - `docs/design/qa/admin-login-u1/a1-login.png`
  - `docs/design/qa/admin-login-u1/a1b-login-error.png`
  - `docs/design/qa/admin-login-u1/a1m-login-390.png`
  - `docs/design/qa/admin-login-u1/a4-logout-confirm.png`

## Required Follow-up
- 无
