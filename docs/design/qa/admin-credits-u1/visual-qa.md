# Visual QA Report: admin-credits-u1（0.25.0 欠款管理与客户往来账本）

## Verdict
- Release: **Pass**
- 环境：隔离临时 PostgreSQL 库 + uvicorn 真实后端 + `admin/dist` 生产构建，真实密码登录，Playwright Chromium 实拍。
- Viewports：1440×900（桌面）与 390×844（手机），覆盖默认有数据态、超还报错态、还款成功态、手机滚动还款态。

## Golden 对照（Approved Golden: `design-demos/polish-v1/admin.html` a7 / `shots/final/a7.png`）
| 区域 | Golden a7 | 0.25.0 实拍 | 结论 |
|---|---|---|---|
| 顶部与统计卡 | 标题「欠款管理」+ 副标 + 导出按钮 + 汇总卡 | 3 张统计卡（当前挂账总额赭色、欠款客户数、本月已收还款松绿）+ 右上「导出欠款表」 | 一致（采用汇总横排） |
| 左侧客户列表 | 欠款客户列表、可搜索 | 搜索框（姓名/手机号）+ 按余额降序客户行（姓名、3-4-4 电话·最近挂账时间、赭色余额），选中松绿底+左侧松绿竖条 | 一致（紧凑行式列表适配手机） |
| 侧栏角标 | 欠款菜单带人数提示 | 「欠款管理」侧栏项显示浅赭胶囊角标（实测 `3` 人），还款后自动刷新 | 一致 |
| 右侧往来账本 | 客户账本、记还款卡、挂账/还款流水 | 客户名+「当前欠款 ¥X」赭色徽标 + 复制号码 + 暖赭底「记一笔还款」卡（金额输入、全部结清 chip、微信收到/现金收到自绘 radio、实时剩余欠款）+ 倒序流水（赊账挂账赭徽 `+¥`、还款销账松绿徽 `-¥`） | 一致 |

## 实测业务与异常交互
- 超还拦截：输入 `9999` 显示内联红字 `还款金额超过当前欠款` 且主按钮禁用（`a7b-credits-overpay.png`）。
- 真实还款成功：对张大姐记还 `¥10` 后顶部状态条 `还款已记入账本，剩余欠款 ¥18.50`，流水即时插入 `-¥10.00` 还款销账，侧栏角标同步减少。
- 手机 390：左右双栏自动变单列，金额、按钮与流水完整显示在屏内无裁切（修后 `a7m2-credits-repay-390.png` 实测 sw=iw=390）。

## P0 / P1 / P2
- P0: None / P1: None / P2: None

## Evidence Reviewed
- `docs/design/qa/admin-credits-u1/a7-credits.png`
- `docs/design/qa/admin-credits-u1/a7b-credits-overpay.png`
- `docs/design/qa/admin-credits-u1/a7c-credits-repaid.png`
- `docs/design/qa/admin-credits-u1/a7m-credits-top-390.png`
- `docs/design/qa/admin-credits-u1/a7m2-credits-repay-390.png`

## Required Follow-up
- 无
