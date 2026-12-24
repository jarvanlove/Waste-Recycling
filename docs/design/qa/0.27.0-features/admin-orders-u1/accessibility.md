# admin-orders-u1 Accessibility（0.27.0）
- 字号实测无 <12px 可见文本；文字对比度沿用 `tokens.css` `--ink`/`--ink-2`（≥4.5:1）。
- 弹窗 `role="dialog" aria-modal="true" aria-label="红冲结算单"`；原因空值提交时在面板内 `role="alert"` 显示错误，不触发原生 alert。
- 所有触发按钮与弹窗按钮均可键盘 Tab 到达，Esc/点遮罩在非提交态可关闭。
