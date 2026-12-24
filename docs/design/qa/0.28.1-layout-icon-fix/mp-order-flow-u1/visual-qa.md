# mp-order-flow-u1 Visual QA（0.28.1 原生图标尺寸修复）
- 对照 Golden `design-demos/polish-v1/mp.html` m3/m4/m7/m8 与 `dir-1-liubai-trust` baseline。
- 问题根因（用户微信开发者工具实机截图反馈）：`<image class="ic-sm">` 只在 `home.wxss`/`mine.wxss` 定义了宽高，而微信页面 wxss 互相隔离，`sell`（7 处）与 `order-detail`（4 处）里的 `ic-sm` 实际无宽高样式，原生 `<image>` 回落默认 320px×240px，导致 `sell` 顶部切换胶囊变成约 248px 高的巨大白框（纸飞机图标占满整块）、`order-detail` 按钮图标撑破并引起横向溢出。
- 修复：`.ic-xs`（26rpx）与 `.ic-sm`（28rpx，含 `flex-shrink: 0`）提升到 `app.wxss` 全局样式；`home`（28rpx）与 `mine`（30rpx）等页面局部规则优先级更高保持原样。
- 托架同步补齐微信原生默认尺寸模拟后实拍：`mp-sell-door-375.png` 与 `mp-sell-station-375.png` 中 `.mode-seg` 高度恢复 **52px**、胶囊内图标均为 **14×14px**（28rpx）；`mp-order-detail-375.png` 中「拨打」「联系站长」图标均为 **14×14px**。
- 人工逐张看图核对 3 张图：切换胶囊小巧清晰、「估重参考」小秤图标正常、详情底栏与站长电话卡图标协调，375 视口 `scrollWidth == clientWidth` 无横向溢出。
