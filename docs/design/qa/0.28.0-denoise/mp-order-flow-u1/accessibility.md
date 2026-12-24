# mp-order-flow-u1 Accessibility（0.28.0）
- 方式切换胶囊与品类勾选、参照卡、开关均未改动热区与 ARIA 属性，键盘/读屏可达性不变。
- `mp-check.json` 实测两屏可见文字 `<12px`（<24rpx）数量为 0；状态与选中态同时有位置/勾选框变化不只靠颜色。
- `statusMeta` 对未知状态回退纯中文「处理中」与 `st-pending` 样式，不再向居民暴露英文状态码。
