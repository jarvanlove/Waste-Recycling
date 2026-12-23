# Accessibility Report: settings-u1

## 实测指标
| 视口/状态 | scrollWidth / innerWidth | 原生 select/number/search | <12px 可见文字 |
|---|---|---|---:|
| 1440×900 设置顶部 | 1440 / 1440 | 0/0/0 | 0 |
| 390×844 设置页 | 390 / 390 | 0/0/0 | 0 |

## 键盘与语义
- **单位自绘 listbox**（替代原生 select）：触发按钮带 `aria-haspopup="listbox"`、`:aria-expanded`；选项容器 `ul[role="listbox"]`，选项 `li[role="option"]`（带勾选图标 + 浅绿高亮）。键盘支持 ArrowDown / Enter / Space 展开与选择、Escape 收起（`onUnitListboxKey`）；浏览器实测预设 5 项存在（`True`）。
- 全部操作按钮高度 36px、主操作按钮 44px，有焦点描边反馈；危险删除按钮有 `title` 说明引用守卫禁用原因（`delTip`），不静默隐藏原因。
- 弹窗最大宽 `min(440px, calc(100vw - 32px))`，在手机 390 下不溢出屏幕；手机上品类行 `flex-wrap` 自动换行不挤压按钮。

## 色彩对比度
| 色板组合 | 实测对比度 | WCAG AA（正文 4.5:1） |
|---|---:|---|
| 松绿主色 `#2F5D3A` 底 + 白字按钮 | 7.64:1 | 通过 |
| 松绿文字 `#2F5D3A` 于浅绿底 `#EDF3EE` | 6.79:1 | 通过 |
| 正文墨色 `#1A1A18` 于纸白 `#FAFAF7` | 16.67:1 | 通过 |
| 次要文字 `#4A4842`（--ink-2）于纸白 `#FAFAF7` | 8.74:1 | 通过 |
| 辅助文字 `#6B6962`（--ink-3）于纸白 `#FAFAF7` / 白 `#FFFFFF` | 5.25:1 / 5.49:1 | 通过 |
| 赭石提示 `#86651D` 于浅赭底 `#FAF4E3` | 4.91:1 | 通过 |
| 危险红 `#A8372B` 于浅红底 `#FBF0EE` | 5.79:1 | 通过 |

## 键盘与焦点
- 自绘控件：所有按钮均为原生 `<button>` 元素，键盘 Tab 可达；输入聚焦态使用 `:focus-within` 松绿描边 + 柔和外发光（`box-shadow: 0 0 0 3px rgba(47,93,58,0.12)`），焦点清晰可见。
- 表单标签：`label` 或 `aria-label` 关联明确（密码框 `#admin-password` 对应可见「登录密码」标签，眼睛切换按钮具备 `aria-label="显示密码"/"隐藏密码"`）。
- 弹层可关闭性：全局抽屉与改期弹窗 Esc 关闭均已浏览器实测通过。

## 已知非阻塞说明
- 局域网 HTTP 非安全上下文下 `navigator.clipboard.writeText` 不可用时会自动降级 `document.execCommand("copy")`；若两者均被浏览器拒绝，则显示「请长按或选中复制」提示文案，绝不虚报已复制（已用单测覆盖降级分支）。
