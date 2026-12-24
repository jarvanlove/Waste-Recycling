# mp-order-flow-u1 Visual QA（0.28.0）
- 对照 Golden `design-demos/polish-v1/mp.html` m3/m4 与 `dir-1-liubai-trust` baseline。
- 保留原生导航标题（「上门收」/「送到站」）与顶部「上门收 / 送到站」切换胶囊（当前方式清晰高亮），删除胶囊下方复读模式名的 `.mode-hint` 行，消除同屏三处说同一件事。
- 删行后分类胶囊、涨跌提示、品类勾选列表、可点估重参考卡与「师傅上门看货 / 到站现场称重」开关依次上移，首屏信息密度更聚焦选品本身。
- 人工看图核对上门与送到两张 375 截图：`mode-hint` 计数为 0，`mode-seg` 存在且高亮正确，`body.scrollWidth === clientWidth` 无横向溢出。
