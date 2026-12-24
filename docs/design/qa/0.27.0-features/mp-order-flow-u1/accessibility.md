# mp-order-flow-u1 Accessibility（0.27.0）
- 参照卡行 `min-height: 88rpx`（44px），`aria-role="button"`，整行可点；免估重开关行 `min-height: 96rpx`，`aria-role="switch"` 与 `aria-checked` 同步，自绘滑块视觉开/关明确且不只靠颜色（滑块左右位置变化）。
- 可见文字实测 `<12px`（即 <24rpx）数量为 0；文字色使用 `--ink` / `--ink-2` 对比度 ≥4.5:1。
- 底栏错误提示保留 `role="alert"` 单一内联条，可点 × 关闭。
