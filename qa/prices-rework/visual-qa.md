# Visual QA — 价目表页/小程序首页 原型保真返工（2026-12-02）

对照原型源文件逐区块核对（dir-1-admin.src.html 价目表模块 L784-948；dir-1.src.html 小程序首页 L501-695）。

## 管理端价目表（impl-admin-prices.png / impl-admin-modal.png vs proto-admin-prices.png）

| 原型区块 | 实现 | 结论 |
|---|---|---|
| 报头：今日价目 20px + 日期行 13px + 徽记胶囊 R3，上下双细线 | 一致（tokens: --ink/--ink-soft/--hairline） | ✅ |
| 发布行：松绿实心钮 44px R1 + 说明文案；发布后变描边"已发布" | 一致，状态来自 GET /categories published | ✅ |
| 表头：品类/计价方式/今日价/昨日价/涨跌·较昨日/操作，12px 0.15em 墨线 | 一致 | ✅ |
| 大类分组标签 12px 0.25em；行高 56 细线；今日价衬线 16px 600 | 一致 | ✅ |
| 涨跌：▲ 绿 / ▼ 墨 / — 平 灰 | 一致（deltaOf） | ✅ |
| 调价弹窗：400px 纸白 R2 墨线框、衬线 22px 当前价与输入、确认绿/取消墨 | 一致（见 impl-admin-modal.png） | ✅ |
| 调价记录：时间 96px + 品类 + 衬线 ¥旧 → ¥新 | 一致，全局记录（changes 不带 category_id） | ✅ |
| 侧边栏外壳：青山回收/站长端、选中绿左线、底部日期 | 一致 | ✅ |

有意差异（已在交付说明点名）：
1. 徽记"示例价目"→ 真实状态"已发布/待发布"。
2. 手写便签（hw-note"今日纸皮涨了两分"）为示例文案，未实现。
3. 弹窗去掉"生效日期"输入 —— 后端 PUT /today 仅当日生效，保留会造假。
4. 调价记录时间格式 12-02 16:06（原型"今天 08:30"），信息等价。

## 小程序首页（impl-mp-home.png vs proto-mp-home.png）

| 原型区块 | 实现 | 结论 |
|---|---|---|
| hero 照片 150px + 标语 21px/300 + 日期行 | 一致（hero.jpg 提取自原型 base64） | ✅ |
| 节头：今日价目 + 居中日期（周X）+ 徽记，下接墨线 | 一致；徽记真实态"今日已更新/沿用昨日价目" | ✅ |
| tabs：全部+五大类，选中松绿 500 + 下划线 22%-22% | 一致（wx.tabs 数据驱动） | ✅ |
| 行：品类名 / 衬线绿价 18px 600 + /单位 + ▲▼ 较昨日 | 一致（group-prices.js 计算 chgText） | ✅ |
| 脚注两行 | 一致 | ✅ |
| 底部：上门收（绿描边）/送到站（墨描边）+ 问一问行 | 一致，fixed 底栏 + 安全区 | ✅ |
| tabBar 首页/订单/我的 松绿选中 | app.json 已配置 | ✅ |

验证方式说明：小程序无法跑 Playwright，impl-mp-home.png 由 qa/prices-rework/build-mp-preview.mjs 托架生成
（真实 API 数据 + 真实 group-prices.js + home.wxss rpx→px），结构与 home.wxml 手工镜像；
小程序运行时逻辑由 node 断言覆盖（test-group-prices.mjs / test-home-seq.mjs / check-structure.mjs）。
