# admin-credits-u1 Accessibility（0.27.0）
- 字号实测无 <12px 文本；账龄红/琥珀徽标文字色与浅底对比 ≥4.5:1。
- 排序切换用原生 `<button>`（非原生 radio/select），支持 Tab 与键盘触发；`data-test="sort-balance"` / `sort-age`。
- 复制成功反馈 `role="status"` 状态条，不只依赖颜色变化。
