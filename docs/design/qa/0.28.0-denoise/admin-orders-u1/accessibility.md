# admin-orders-u1 Accessibility（0.28.0）
- DatePicker 输入框分别带 `aria-label="开始日期"` / `aria-label="结束日期"`，支持键盘输入与回车查询，弹层支持 Esc / 外点关闭；日期弹层按钮原生 `<button>` 可 Tab 聚焦。
- 「导出表格」按钮文案自说明，不依赖图标猜测；导出结果有可见状态提示。
- 实测 1440 与 390 可见文字全部 ≥12px，无横向溢出。
