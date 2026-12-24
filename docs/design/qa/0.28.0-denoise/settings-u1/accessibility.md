# settings-u1 Accessibility（0.28.0）
- 型号参考折叠按钮为原生 `<button class="suggest-toggle">`，带 `:aria-expanded` 与 `aria-controls="model-suggest-list"`，键盘 Tab 可达、Enter/Space 触发；内部型号 chips 仍为 `<button>`。
- 供应商 radio 与开关维持自绘控件且键盘可达；「密钥状态」为纯文本标签。
- 实测桌面与手机 `<12px` 文字数为 0，按钮与状态文字对比度 ≥4.5:1，禁用按钮 `opacity: 1`。
