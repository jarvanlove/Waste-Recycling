# admin-desk-u1 Visual QA（0.28.0）
- 对照 Golden：`design-demos/polish-v1/admin.html` a5 与 `dir-1-liubai-trust` baseline。
- 桌面 1440 顶栏删除同名大标题「称重结算台」与重复副标，改为左侧一行轻量业务汇总「今日已结 0 单 · 已付 ¥0.00」+ 右侧「按品类称重 / 混装一口价」分段，下方三栏作业区直接顶上来，首屏称重与明细面积增大。
- 手机 390 由外壳 `.mob-bar` 显示唯一标题「称重结算台」，页内仅有「今日已付 0 单 · ¥0.00」一行业务数字，品类胶囊与大号称重输入纵向排布清晰。
- 逐张人工看图核对：`desk-1440.png`、`desk-mobile-390.png` 均无重复标题、无文字重叠、无横向溢出（`scrollWidth == innerWidth`），全页 `.d-title` 计数为 0。
