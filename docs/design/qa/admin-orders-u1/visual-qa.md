# Visual QA Report: admin-orders-u1

## Verdict
- Release: **Pass**
- 对照方向：Approved Golden `design-demos/polish-v1/admin.html`（`dir-1-liubai-trust` baseline 不变）

## 修复核对清单
- 切换「看板视图 / 历史订单」时页面主标题恒为「订单看板」，tab 按钮位置实测点击前后 `x` 坐标分别为 `531` / `531`（无位移跳动）。
- 卡片展示完整单号（点击可复制），去掉「···」截断单号（实测 `hasTruncOrderNo=False`）与冗余「设时间」小按钮；「取消」改红描边危险按钮 `d-btn-danger-o`；顶部统计卡副行精简对齐。
- 历史订单日期输入连续数字自动补 `-` 掩码，实测键入 `20261209` 后输入框值为 `2026-12-09`；无电话无联系人散客单合并显示「未留联系方式」。
- 改期弹窗（`ReslotModal`）日期单一数据源：手动输入 `2026-12-28` 时快捷日期高亮取消数（`.q-day.on` 残留）=0，时段列表框有圆角描边（`listboxBox={'bw': '1px', 'br': '10px'}`）。

## 固定视口与关键几何实测（Playwright，真实后端 + 隔离临时库 dist 托管）
| 场景 | innerWidth | docScrollWidth | <12px 文字元素数 | 原生 select/number/search 数 |
|---|---:|---:|---:|---:|
| orders_board | 1440 | 1440 | 0 | 0 |
| orders_history | 1440 | 1440 | 0 | 0 |
| orders_reslot_modal | 1440 | 1440 | 0 | 0 |
| orders_mob | 390 | 390 | 0 | 0 |

## 打磨环
1. 修前切到历史 tab 标题变「历史订单」且左列宽度变化导致 tab 按钮右移跳动；固定 H1 + 顶栏不换行布局后实测坐标稳定。
2. 修前日期输入裸输 8 位数字无分隔符、改期弹窗手动改日期后快捷卡仍亮着造成状态矛盾；补输入掩码与单一 `customDate` 源后实测通过。
