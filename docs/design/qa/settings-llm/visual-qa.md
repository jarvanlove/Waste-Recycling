# settings-llm-u1 Visual QA — 0.13.0

日期：2026-12-09 ｜ 环境：uvicorn :8000（ADMIN_TOKEN=dev-admin-token，真 .env 凭据）+ vite :5173 ｜ 视口 1440x900

## 证据
- `impl-settings-llm.png` — 设置页整页（含新区块，真数据态）
- `impl-settings-llm-section.png` — 问一问引擎区块默认态（radio 选中 MiniMax 主用 / 输入留空占位 / switch 关 / Key 状态行）
- `impl-settings-llm-chips.png` — 点「刷新可选模型」后建议 chips（**真实官方接口返回**：MiniMax 列 MiniMax-M4/M3.1-Flash/M3/M2.7/…，DeepSeek 列 deepseek-flash/deepseek-v4-pro；embedding 等非 chat 项已过滤）

## 检查结果
- ✅ UI 铁律：radio/switch 全部自绘（radio 圆点 + 文字、switch-dot），无原生 select/checkbox 外观
- ✅ 零新增 hex：区块色值全部走 --pine/--ink/--ink-soft/--paper/--hairline-soft 既有 token
- ✅ dir-1 语言：模块头单墨线、细线表行、墨绿实底主按钮，与 settings-u1 区块一致
- ✅ 状态覆盖：default（默认态截图）/ loading（保存中按钮文案，vitest 覆盖）/ disabled（供应商未配置时 radio disabled + 提示，vitest 覆盖）/ error（失败 toast 不落已保存态，vitest 覆盖）
- ✅ 数据契约：页面只显示 configured 布尔，无 key 外泄（截图 Key 状态行仅「已配置」）

## Accessibility
- radio/switch 为 button 实现，键盘可达（Tab 聚焦 + focus-visible，既有 tokens.css 焦点环）
- 自绘 switch 有文字标签「自动跟随最新」+ 说明文案，非纯图标
- chips 为 button，可 Tab 遍历，点击回填对应输入框

结论：**通过**。唯一环境注记：verify 脚本结束后 dev 库 provider 恢复为 rule，本次截图前显式 PUT 回 minimax 以呈现完整交互态。
