# inventory-u1 Visual QA（0.28.0）
- 删仅含重复「库存」大标题/日期副标的整个 `.d-topbar`，页面直接以 3 张在库概览 KPI 卡开始（左栏「库存」菜单高亮唯一表达位置）。
- 截图复核发现「混装暂存批次」卡与下方品类结余表因 `.panel` 无 `margin-top` 贴在一起，已补 `.panel { margin-top: 16px }` 并重新实拍；重拍 `inventory-1440.png` 确认概览卡、混装批次卡、品类结余卡、出入库流水卡四段之间均为 16px 均匀留白，无贴边、无横向溢出。
- 出入库流水品类下拉确认为自绘 `flow-cat-btn` + listbox（非原生 `<select>`）。
