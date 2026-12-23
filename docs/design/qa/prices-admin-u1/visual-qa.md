# Visual QA Report: prices-admin-u1

## Verdict
- Release: **Pass**
- 对照方向：Approved Golden `design-demos/polish-v1/admin.html`（`dir-1-liubai-trust` baseline 不变）

## 修复核对清单
- 干净态吸底保存条完全不渲染（`.save-bar` 仅 `changedRows.length > 0` 时出现），不再常驻遮挡最后一行「旧衣物	其他	元/kg	」；实测该行中心点 `elementFromPoint` 返回 `inSaveBar=False`、可见保存条 `False`。
- 行内改价后变更行浅绿底 + 左侧松绿竖条高亮、吸底「保存全部修改」条立即出现（`saveBarVisible=True`），页面底部预留 110px 内边距保证末行不被遮挡。
- 生效徽记改为直白文案「今日沿用 M月D日 价目 · 改价即生效 / 今日价已更新 M月D日 · 改价即生效」，单位列合并为 `元/kg` 单列；调价记录新增「全部/涨价/降价」chips、品类名筛选、每页 10 条分页与「共 X 条 · 当前显示 Y 条」计数（本环境播种 14 次调价实测）。

## 固定视口与关键几何实测（Playwright，真实后端 + 隔离临时库 dist 托管）
| 场景 | innerWidth | docScrollWidth | <12px 文字元素数 | 原生 select/number/search 数 |
|---|---:|---:|---:|---:|
| prices_clean | 1440 | 1440 | 0 | 0 |
| prices_modified | 1440 | 1440 | 0 | 0 |
| prices_logs | 1440 | 1440 | 0 | 0 |
| prices_mob | 390 | 390 | 0 | 0 |

## 打磨环
1. 修前干净态吸底保存条常驻盖住「旧空调」行且行高亮不明显；改为无变更不渲染、行内左侧竖条+浅绿底双编码后重拍确认。
