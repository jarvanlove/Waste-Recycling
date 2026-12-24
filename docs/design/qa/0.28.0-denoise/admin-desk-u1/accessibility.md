# admin-desk-u1 Accessibility（0.28.0）
- Playwright 实测桌面 1440 与手机 390 可见叶子文本 `<12px` 违规数为 0；顶栏汇总用 `--ink-2` 对比度 ≥4.5:1。
- 顶栏汇总为纯静态文本 `<div class="topbar-summary">`，不抢占 tab 顺序；分段切换仍为原生 `<button>` 键盘可达，焦点描边保持松绿 `focus-visible`。
- 未新增原生 select / number / search / date 控件。
