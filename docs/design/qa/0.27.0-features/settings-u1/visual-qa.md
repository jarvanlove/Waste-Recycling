# settings-u1 Visual QA（0.27.0）
- 对照 `dir-1-liubai-trust` baseline 与 Golden `design-demos/polish-v1/admin.html` a11 卡片语言。
- 真实 Tab 选项卡由 3 个扩为 4 个（站点信息 / 品类管理 / 引擎配置 / 账号安全），一次仅显示当前面板，选中态白底松绿字圆角清晰。
- 「账号安全」单卡承载修改登录密码：三行 label 左对齐、`.pwd-input` 复用 `.site-input` 圆角与边框样式（独立类名不污染模型输入框选择器）、松绿主按钮与右侧一行短提示「改后需用新密码重新登录」。
- 按用户 4 条原则去冗余：删顶栏副标、地址 placeholder 长说明、供应商 radio 右侧 hint、模型两段长 help 与 `.env` 管理括注。
- 1440 与 390 均无横向溢出。
