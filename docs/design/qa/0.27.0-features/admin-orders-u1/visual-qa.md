# admin-orders-u1 Visual QA（0.27.0）
- 对照 Golden `design-demos/polish-v1/admin.html` a4 与 `dir-1-liubai-trust` baseline。
- 顶部删除与「看板视图 / 历史订单」Tab 重复的副标，信息层级更干净。
- 今日已完成卡在完成信息下方右对齐提供轻量「红冲」链接，不打乱卡片栅格；点击打开与取消弹窗一致的 `u-overlay`/`u-modal` 圆角弹窗，标题 + 单号实付副行 + `VoidPanel`，遮罩下卡片状态清晰可辨。
- 免估重看货单未填重量时卡片显示「待实称定价」与「纸板 待称」摘要，不误导为「预估 ¥0.00」；详情展开与历史明细对 `weight=null` 显示「待称」，无 `nullkg`。
- 1440 与 390 视口 `documentElement.scrollWidth === innerWidth`，无横向溢出。
