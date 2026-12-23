# Visual QA Report: settings-u1（0.24.0 设置页精准修改：品类按钮规格、单位 listbox、站点信息）

## Verdict
- Release: **Pass**
- Reviewed viewports: 1440×900 与 390×844。

## 与 Golden / 0.24.0 计划逐项对照
计划要求「精准修改，不重写业务逻辑骨架」，本轮保留纸感细线分区结构并做以下对齐：
| 计划/设计项 | 落地结果 | 截图证据 |
|---|---|---|
| 大类行与子品类行操作按钮统一规格 | 编辑/删除共用 `.cat-op-btn`（36px 高、最小宽 64px、圆角 9px） | `s1-settings-top.png` |
| 删除按钮清晰红字描边，不像浅粉 disabled | 可删除态改为 `rgba(168,55,43,0.55)` 红描边 + `var(--danger)` 红字；因引用守卫不可删的项（`has_refs=true`，带 `title` 悬浮说明原因）保留浅红字与禁用光标 | `s1-settings-top.png` |
| 品类单位编辑（weight 锁定 kg，unit 自绘 listbox + 自填 ≤4 字） | 按重项显示只读说明「kg（按重计价固定为公斤）」；按件项为 `.unit-listbox-btn`（`aria-haspopup="listbox"`、`:aria-expanded`、ArrowDown/Enter/Space 展开、Escape 收起）+ 5 个预设项（台/个/件/只/捆）+ 自填输入框（maxlength 4）。行标签显示「按重 · kg」「按件 · 台」 | `s2-settings-unit-listbox.png`（展开态实拍 5 个预设项与勾选标记） |
| 站点电话提示「填后小程序端可一键拨打」 | 联系电话下方常驻 `.phone-hint`：「填后小程序端可一键拨打，请填写有效座机或 11 位手机号」 | `s3-settings-llm.png`（在 settings-llm-u1 目录上半部分可见） |
| 清除 ElementPlus | `SettingsView.vue` 零 `element-plus` 引用；原 `ElMessage` 改为页顶内联 `.u-banner-ok[role=status]` / `.u-banner-err[role=alert]`；`v-loading` 改为普通「品类加载中…」行 | 全部截图 |

## P0 / P1 / P2
- P0: None / P1: None / P2: None

## 关键实测
- 自绘单位 listbox 预设项数量：True
- 390 手机页设置横向溢出：0（`390 / 390`）

## Evidence Reviewed
- Approved design sources: `design-demos/polish-v1/admin.html`, `design-demos/polish-v1/shared.css`
- Browser screenshots:
  - `docs/design/qa/settings-u1/s1-settings-top.png`
  - `docs/design/qa/settings-u1/s2-settings-unit-listbox.png`
  - `docs/design/qa/settings-u1/s1m-settings-390.png`

## Required Follow-up
- 无
