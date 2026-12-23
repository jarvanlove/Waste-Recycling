# Visual QA Report: ledger-u1

## Verdict
- Release: **Pass**
- 对照方向：Approved Golden `design-demos/polish-v1/admin.html`（`dir-1-liubai-trust` baseline 不变）

## 修复核对清单
- 汇总卡明确区分现金/微信已付、赊账挂账与卖货收入，还款销账独立成行不重复计入收购支出；行内「赊账挂账/还款销账」标签语义清晰。
- 本周收支趋势图柱条全宽均匀铺开、横轴标签改 HTML 12px 真实字号（不再随 SVG viewBox 拉伸放大），容器与卡片边距对齐无横向溢出（实测桌面 `docScrollWidth=1440`）。
- 筛选 chips、分页器与表格卡片圆角统一；手机 390 实测 `docScrollWidth=390` 无横向滚动、无 `<12px` 文字。

## 固定视口与关键几何实测（Playwright，真实后端 + 隔离临时库 dist 托管）
| 场景 | innerWidth | docScrollWidth | <12px 文字元素数 | 原生 select/number/search 数 |
|---|---:|---:|---:|---:|
| ledger_desk | 1440 | 1440 | 0 | 0 |
| ledger_bottom | 1440 | 1440 | 0 | 0 |
| ledger_mob | 390 | 390 | 0 | 0 |

## 打磨环
1. 修前本周图表宽度与上方卡片不对齐、赊账与还款文案在流水里容易误读为重复收支；重排卡片宽度与独立标签后重拍确认。
