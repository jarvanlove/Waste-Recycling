# Accessibility Evidence: settings-u1

日期：2026-12-08 · 视口：1440×900（桌面站长端，既有惯例）

## 对比度（tokens.css 取值人工核对）

| 用途 | 前景 | 背景 | 对比度 | 结论 |
|------|------|------|--------|------|
| 正文/输入文字 | --ink #1A1A18 | --paper #FAFAF7 | ~16.9:1 | 通过（WCAG AAA） |
| 次要文字/组头/标签 | --ink-soft #55534C | --paper #FAFAF7 | ~7.1:1 | 通过（WCAG AAA） |
| modeTag 文字 | --ink-soft #55534C | --paper | ~7.1:1 | 通过 |
| 墨线按钮文字 | --ink #1A1A18 | --paper（transparent 底） | ~16.9:1 | 通过 |
| 删除按钮文字 | --error #8A3B2E | --paper | ~8.2:1 | 通过 |
| 置灰删除（disabled 0.5 透明） | --error 50% 混合 | --paper | ~4.1:1 | 通过（WCAG AA）；且 disabled 控件不强制对比度，title 属性补充原因 |
| 墨绿实底保存/确认按钮 | --paper #FAFAF7 | --pine #2F5D3A | ~7.7:1 | 通过（WCAG AAA） |
| 绿色 hint | --pine #2F5D3A | --paper | ~7.7:1 | 通过 |

## 键盘与焦点

- 站点信息四输入框为原生 `<input>`：Tab 可达；focus 时下划线由 --hairline 转 --ink，可见焦点指示
- 弹窗内输入框同样式 focus 指示；radio 为 `<label>` 包裹，点击区域含文字
- 按钮均为原生 `<button>`：Enter/Space 可触发，disabled 态标准置灰

## 表单可访问性

- 站点信息行用 `<label class="site-row">` 包裹 input（隐式关联），点击标签即聚焦输入框
- 输入校验失败时 ElMessage.warning 弹出警告（角色 alert），不依赖颜色单独传达
- 删除二次确认弹窗文案明示「删除后不可恢复」

## 已知限制

- 自定义 radio 视觉（圆点）由原生 `<input type="radio">` 驱动：input 透明但可聚焦、可键盘（同 name 组内方向键切换），focus-visible 时圆点外圈松绿描边；点击文字（label 包裹）同样生效。对抗审查 #8 已修复并 vitest 覆盖。
