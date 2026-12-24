# settings-u1 Accessibility（0.27.0）
- 4 个 Tab 均为 `role="tab"` 挂在 `role="tablist"` 下，`aria-selected` 同步，支持 ArrowLeft/ArrowRight 循环切换；面板 `role="tabpanel"`。
- 3 个密码框均为 `type="password"`，分别带 aria-label「当前密码」「新密码」「确认新密码」；错误用页面既有内联状态条呈现，不弹原生对话框。
- 实测所有可见文字 ≥12px，390 无横向滚动。
