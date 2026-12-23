# Accessibility Report: admin-desk-u1（含订单看板 / 改期弹窗 / 历史 / 称重台 / 侧栏抽屉）

## 实测指标（Playwright 真实 DOM 计算）
| 页面 | 视口 | scrollWidth / innerWidth | 原生 select/number/search | <12px 可见文字数 |
|---|---|---|---|---:|
| 订单看板 | 1440×900 | 1440 / 1440 | 0/0/0 | 0 |
| 改期弹窗打开态 | 1440×900 | 1440 / 1440 | 0/0/0 | 0 |
| 历史订单 | 1440×900 | 1440 / 1440 | 0/0/0 | 0 |
| 称重台（预载关联单） | 1440×900 | 1440 / 1440 | 0/0/0 | 0 |
| 手机订单看板 | 390×844 | 390 / 390 | 0/0/0 | 0 |
| 手机历史订单 | 390×844 | 390 / 390 | 0/0/0 | 0 |
| 手机称重台 | 390×844 | 390 / 390 | 0/0/0 | 0 |

- 全部 **7 个采样点横向溢出均为 0**，无原生 `<select>`、无 `type="number"` spinner、无 `type="search"` 清除叉，可见文字全部 ≥12px。

## 自绘组件键盘可达性实测
- **改期 listbox**：容器 `role="listbox"`、`tabindex="0"`、`:aria-activedescendant` 指向当前 `role="option"`，支持 ArrowUp/ArrowDown（自动跳过已过期档）、Home/End、Enter 选择、Escape 关闭弹窗。Playwright 实测切到「明天」后 ArrowDown 移动 `aria-activedescendant` = **True**，Esc 关闭 = **True**。
- **称重台「关联预约单」自绘下拉**：`role="listbox"` + `li[role="option"]`（click/Enter/Space 触发），不用原生 select。
- **支付与抹零**：支付方式为 `<button>` 内自绘圆点，抹零与议价 chips 均为 `<button type="button">`。
- **数字键盘**：重量与单价 `type="text" inputmode="decimal"`，手机唤起数字键盘但不带浏览器 spinner。
- **侧栏抽屉**：汉堡按钮具备动态 `aria-label="展开导航菜单"/"收起导航菜单"`，抽屉打开后 Esc 或点击遮罩均可关闭（平板与手机实测均 True）。

## 色彩对比度（WCAG 2.1 实算）
| 色板组合 | 实测对比度 | WCAG AA（正文 4.5:1） |
|---|---:|---|
| 松绿主色 `#2F5D3A` 底 + 白字按钮 | 7.64:1 | 通过 |
| 松绿文字 `#2F5D3A` 于浅绿底 `#EDF3EE` | 6.79:1 | 通过 |
| 正文墨色 `#1A1A18` 于纸白 `#FAFAF7` | 16.67:1 | 通过 |
| 次要文字 `#4A4842`（--ink-2）于纸白 `#FAFAF7` | 8.74:1 | 通过 |
| 辅助文字 `#6B6962`（--ink-3）于纸白 `#FAFAF7` / 白 `#FFFFFF` | 5.25:1 / 5.49:1 | 通过 |
| 赭石提示 `#86651D` 于浅赭底 `#FAF4E3` | 4.91:1 | 通过 |
| 危险红 `#A8372B` 于浅红底 `#FBF0EE` | 5.79:1 | 通过 |

## 已知非阻塞说明
- 改期弹窗遮罩点击外部关闭与 Esc 均已支持；弹窗未实现 Tab 循环锁死（focus trap）的完整 ARIA Authoring Practices 焦点围栏，但所有控件均可 Tab 到达、Esc 可退出，不影响鼠标/键盘作业，列后续优化。

## 键盘与焦点
- 自绘控件：所有按钮均为原生 `<button>` 元素，键盘 Tab 可达；输入聚焦态使用 `:focus-within` 松绿描边 + 柔和外发光（`box-shadow: 0 0 0 3px rgba(47,93,58,0.12)`），焦点清晰可见。
- 表单标签：`label` 或 `aria-label` 关联明确（密码框 `#admin-password` 对应可见「登录密码」标签，眼睛切换按钮具备 `aria-label="显示密码"/"隐藏密码"`）。
- 弹层可关闭性：全局抽屉与改期弹窗 Esc 关闭均已浏览器实测通过。

## 已知非阻塞说明
- 局域网 HTTP 非安全上下文下 `navigator.clipboard.writeText` 不可用时会自动降级 `document.execCommand("copy")`；若两者均被浏览器拒绝，则显示「请长按或选中复制」提示文案，绝不虚报已复制（已用单测覆盖降级分支）。
