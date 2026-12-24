# admin-login-u1 Visual QA（0.27.0）
- 对照 Golden `design-demos/polish-v1/admin.html` a1 登录页与 `dir-1-liubai-trust` baseline。
- 自助改密成功跳转 `/login?pwd=1` 时，在密码输入框上方显示浅绿圆角 `role="status"` 提示「密码已修改，请用新密码登录」，与登录页卡片圆角对齐；普通访问 `/login` 不显示该提示。
- 1440 与 390 截图实测居中、无横向溢出。
