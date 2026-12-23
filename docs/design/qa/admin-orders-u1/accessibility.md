# Accessibility Report: admin-orders-u1

## 文字对比度
| 色板组合 | 实测 WCAG 对比度 | 结论 |
|---|---:|---|
| 松绿主按钮 `#2F5D3A` + 白字 | 7.64:1 | 通过（≥4.5:1） |
| 禁用态主按钮 `#5a7a63` + 白字（0 欠款导出等禁用态实测） | 4.77:1 | 通过（≥4.5:1，白字禁用不再半透明发虚） |
| 正文墨色 `--ink` 于纸白底 / 白卡 | ≥14:1 | 通过 |
| 辅助文字 `--ink-2` / `--ink-3` 于白卡与浅底 `#f1f4ee` | ≥5.2:1 | 通过 |
| 红描边危险操作按钮 / 浅红错误提示 | ≥5.5:1 | 通过 |

- 视图切换使用 `role="tablist"` / `role="tab"` 原生 button；日期输入带 `aria-label`（开始日期/结束日期/其他预约日期）；复制单号按钮带 `aria-label`；改期弹窗时段自绘 listbox 键盘可达。
- 全采集 `pageErrors` = 0；所有受检页面 `select` / `input[type=number]` / `input[type=search]` 计数均为 0，可见文字字号均 ≥12px，横向 `scrollWidth` 均不超过视口宽度。
- 全部自绘按钮/输入框键盘可达（原生 `<button type="button">` / `<input>` + `:focus-visible`），自绘 listbox 保留方向键与 Esc 交互；状态提示不依赖一闪而过的第三方 toast。

## 自动化测试佐证
- 管理端 vitest 全量 128 通过；`vite build` 通过且产物不含任何静态 token。
