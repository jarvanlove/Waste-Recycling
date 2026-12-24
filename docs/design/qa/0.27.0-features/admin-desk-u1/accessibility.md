# admin-desk-u1 Accessibility（0.27.0）
- 文字字号：Playwright 实测桌面与手机可见叶子文本节点 `font-size >= 12px` 违规数为 0（详见 `../browser-check.json`）。
- 对比度：`DupBar` 主按钮松绿底白字、次按钮白底墨字；禁用主按钮实色 `#5a7a63` 白字 `opacity: 1`（≥4.5:1）。
- 键盘与焦点：`DupBar` 与 `VoidPanel` 全部为原生 `<button>` 可 Tab 聚焦；`.dup-cancel` aria-label「取消重复品类选择」；`.void-input` aria-label「红冲原因」；`focus-visible` 有 2px `var(--pine)` 外描边；错误提示 `role="alert"`，成功状态 `role="status"`。
- 无原生 select / number / search / date 控件。
