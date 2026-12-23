# Visual QA Report: admin-credits-u1

## Verdict
- Release: **Pass**
- 对照方向：Approved Golden `design-demos/polish-v1/admin.html`（`dir-1-liubai-trust` baseline 不变）

## 修复核对清单
- 有欠款时客户姓名、电话、欠款余额与明细流水（「赊账挂账」/「还款销账」）展示清楚，支持复制电话、全部结清与还款金额校验。
- 0 欠款态（Playwright route mock GET 返回空列表，未污染数据库）禁用「导出欠款表」，实测 `exportDisabled=True`；禁用按钮浅灰实底（#E4E8E1）深灰字对比 ≥4.5:1，视觉上一眼可辨为禁用；同时展示称重台赊账挂账操作引导（实测 `hasGuide=True`），不再是空表格。
- 手机 390×844 实测 `docScrollWidth=390` 无横向溢出。

## 固定视口与关键几何实测（Playwright，真实后端 + 隔离临时库 dist 托管）
| 场景 | innerWidth | docScrollWidth | <12px 文字元素数 | 原生 select/number/search 数 |
|---|---:|---:|---:|---:|
| credits_desk | 1440 | 1440 | 0 | 0 |
| credits_empty | 1440 | 1440 | 0 | 0 |
| credits_mob | 390 | 390 | 0 | 0 |

## 打磨环
1. 修前 0 欠款时导出按钮仍可点且禁用态用半透明白字看不清、空态只给一张空表；改浅灰实底深灰字禁用 + 业务引导后 route mock 实拍确认。
