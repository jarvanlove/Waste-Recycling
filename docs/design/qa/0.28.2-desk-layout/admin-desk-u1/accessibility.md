# admin-desk-u1 Accessibility（0.28.2）
- 移除品类列表内部滚动容器后，全部品类按钮在文档流中一次性键盘 Tab 可达，不再陷入嵌套滚动区；品类按钮高度 53px，点击热区充足，文字 14px / 单价 12px 均 ≥12px。
- 结算面板所有输入框保留 `aria-label`，抹零/议价 chips 为原生 `<button type="button">`，关联待办按钮保留 `aria-haspopup="listbox"` 与 `:aria-expanded` 状态。
- 禁用主按钮沿用全局 `.d-btn-p:disabled` 实色松绿 `#5a7a63` 配白字（对比度 4.77:1 ≥ 4.5:1，opacity 1）。
