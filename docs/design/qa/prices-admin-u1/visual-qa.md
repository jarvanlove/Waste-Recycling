# Visual QA Report: prices-admin-u1（0.24.0 今日价目行内批量改价）

## Verdict
- Release: **Pass**
- Reviewed viewports: 1440×900 与 390×844。

## Golden 对照（`design-demos/polish-v1/admin.html` 屏 a6 与 am3）
| 项 | Golden a6 / am3 | 0.24.0 实拍 | 结论 |
|---|---|---|---|
| 顶栏 | 「今日价目」+「当前执行 M月D日 价目」浅绿徽记 + 「按昨日价填入」次按钮 | 完全一致（`effective_date` 来自后端真实字段） | 一致 |
| 筛选 chips | 圆角胶囊浅灰底，选中松绿实心白字 | 完全一致（打磨环修复 `--r-pill` token 未定义导致直角的问题） | 一致 |
| 表格 7 列 | 品类 / 所属大类 / 计价单位 / 今日执行价 / 昨日价 / 涨跌对比 / 状态 | 完全一致；计价单位用纯标签 `.unit-pill`（改单位放设置页，避免在价目页误改单位影响结算口径） | 一致（有意简化） |
| 行内改价与变更行 | 白底圆角输入框 `¥ 0.80`，修改行整行浅绿底，状态「● 已修改待保存」 | 完全一致（`tr.row-mod`），输入 `type="text" inputmode="decimal"` 两位小数规范化 | 一致 |
| 底部保存栏 | 「已改 N 项：… + 放弃修改 + 保存全部修改（N）」 | 精修为 **sticky 吸底浮动栏**，长表格滚到任意位置都能直接保存，首屏截图内完整可见 | 优于 Golden 可达性 |
| 「按昨日价填入」 | 填入昨日价草稿 | 只填草稿、不调接口，顶部绿条提示确认后保存生效 | 一致 |
| 保存反馈 | Golden 未画成功提示 | 内联 `role="status"` 横幅「已保存，小程序端立即生效（本次更新 N 项）」，保存后 `.row-mod` 清零；失败 `role="alert"`，无 ElMessage | 一致 |
| 无发布动作 | 取消「发布今日价目」 | 页面无「发布今日价目」按钮（实测 `True`），保存即写库全员生效 | 一致 |
| 390 手机（对照 am3） | 卡片列表改价 + 底部「保存全部修改（N）」 | 卡片式改价：名称+「已修改」状态 / 昨日价与涨跌 / 大号价格输入框，修改卡绿底高亮；底部吸底「放弃修改 + 保存全部修改（1）」 | 一致（输入框更大，利于手机点按） |

## P0 / P1 / P2
- P0: None / P1: None / P2: None

## 关键交互实测
- 行内改 3 行后 `tr.row-mod` 计数：3
- 保存成功横幅：`已保存，小程序端立即生效（本次更新 3 项）`；保存后变更行清零：True
- 无发布按钮：True

## Evidence Reviewed
- Approved design sources: `design-demos/polish-v1/admin.html`, `design-demos/polish-v1/shots/final/a6.png`, `am3.png`
- Browser screenshots:
  - `docs/design/qa/prices-admin-u1/a6-prices-inline.png`
  - `docs/design/qa/prices-admin-u1/a6b-prices-saved.png`
  - `docs/design/qa/prices-admin-u1/a6m-prices-390.png`
  - `docs/design/qa/prices-admin-u1/a6m-prices-390-modified.png`

## Required Follow-up
- 无
