# Accessibility — 库存（2026-12-08）

- 对比度：墨黑 --ink #1A1A18 / 次级墨 --ink-soft #55534C 于纸白 --paper #FAFAF7 ≥ 4.5:1；松绿 --pine #2F5D3A 仅用于在库总件数值，不作正文文字；错误红 --error #8A3B2E 仅用于失败横幅。
- 单位不只靠位置：结余列按重 "kg" / 按件 "台" 文字显式标注；汇总三格同。
- 数字可读性：结余/汇总全部 tabular-nums + Noto Serif SC；时间 tabular-nums。
- 触控目标：重试按钮 32px 高（错误恢复为低频操作，旁有文字说明，非主要操作）；菜单项沿用外壳 44px。
- 空态语义：「暂无入库记录，结算成功后自动入库」说明原因与下一步，非空白页。
- 防旧响应：reloadSeq 序号防迟到的旧响应覆盖新数据（失败重试后数据一致）。
- 原生语义：按钮均为原生 `<button>`；表头与行为 div flex 行（与流水账/结算台同裁定：数据量小、视觉原型驱动，V1 不上 table 语义）。
- 已知限制：无焦点管理需求（无弹窗）；与流水账一致的自绘行无 ARIA 表格角色（V1 接受）。
- 0.11.0：出库方向标「出库」为 11px 文字徽章（非仅颜色区分，与「入库」文字并列）；--error #8A3B2E 徽章文字于纸白 ≥ 4.5:1。
- 0.18.0：流水品类筛选为自绘 listbox（UI 铁律禁原生 select）：`button[aria-expanded]` + `div[role=listbox]` + `button[role=option][aria-selected]`，Enter/Space 开合、ArrowUp/Down 按聚焦项移动、Enter 选中、Esc 回焦触发钮、focusout 关闭；方向筛选为 `role="group" aria-label="流水方向"` 分段按钮；分页按钮首末页 `disabled`，加载中禁重点；列表请求带序号守卫防旧响应覆盖。
