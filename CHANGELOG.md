# CHANGELOG

## [0.28.3] - 2026-12-24

### 功能
- **称重结算台桌面工作台撑满首屏高度**：解决 1080p 宽屏（尤其浏览器 90% 缩放，CSS 视口约 2128×1039）下卡片只到页面约 80% 高度、下方留出一大条灰底空白的问题。桌面工作区 `.desk-workspace` 改为 `min-height: calc(100vh - 84px)` 与弹性等高（`align-items: stretch`），左右卡片底部统一贴到距视口底边约 16px 的位置，页面本身不出现纵向滚动条。
- **新增空间分配给内容本身而不是留白**：左侧品类两列按钮随可用高度按比例舒展（分类标题行保持 `auto` 紧凑贴在按钮上方，所有品类按钮等高齐整）；右上方称重卡内部「实称重量」显示框随卡片高度自然增高，散客输入组保持垂直居中；右下方明细卡左侧列表区承接剩余高度，右侧结算面板拆为「抹零 / 议价说明 / 合计实付 / 结算方式 / 确认付款」五个独立功能块均匀分布（实测块间最大间距 13–43px，不聚成单一大空洞）。
## [0.28.2] - 2026-12-24

### 功能
- **称重结算台桌面重构为两区布局（推翻 0.28.1 三栏内嵌滚动方案）**：解决用户指出的「两边长、中间短」以及 0.28.1 越改越差的问题——去掉 `max-width: 1440px` 居中容器两侧大片灰边、去掉左右卡内嵌滚动条与底部半截裁切（如「废玻璃」）、去掉右侧明细卡中间被撑出的大空白洞。新结构：左栏「选品分类」360px 通栏完整平铺，品类两列大按钮（单数尾项自动通栏，不留半格空洞）；右侧上方「称重卡 + 客户信息卡」左右并排、底边齐平，右侧下方「本单明细」通栏卡片内部左为明细列表（空态为居中虚线待填面板）、右为独立的抹零/议价/合计/实付/结算方式/确认付款结算面板。
- **布局几何自动化验收与视觉核对**：Playwright 在 1920×1080 与 1440×900 两视口、空明细与 2 行明细两态实测：左右主体卡片底边差 ≤3px、称重与客户卡底边差 0px、顶栏文字左缘与左卡左缘对齐（24px 页边距）、模式切换右缘与右侧卡右缘对齐、左栏无内部滚动且最后一个品类完整不裁切、确认付款按钮在 1440×900 首屏内完整露出，手机 390×844 单流布局不受影响。

### 设计原理
- 收银台动线是「左货架选品 → 右上方称重定客户 → 右下方看小票收款」，右侧纵向叠放上下两组让中间不再只有一张短称重卡，自然消除「两边长中间短」
- 用两列大按钮填满左侧自然高度，而不是用 CSS 固定高度 + `overflow-y: auto` 把外框硬拉长——硬拉伸只会制造灰滚动条和半截文字，无法解决内容分布失衡

### 注意事项
- 纯桌面端展示层与布局结构变更，无 schema/接口变更；保留 `cols` 类兼容原有 `.cols .radio-item` 测试选择器，手机 `isMobile` 分支模板未改动。
## [0.28.1] - 2026-12-24

### 功能
- **称重结算台桌面三栏对称与首屏适配**：修复宽屏（如 1920）中间称重栏被拉到近千像素、右栏「本单明细」被挤窄、左中右三张卡底部参差不齐的问题。三栏宽度调整为左 248px、右 420px、中间弹性均衡（1920 下约 692px、1440 下约 476px），整体容器居中且顶栏左右边缘与三栏外边缘精确对齐；三栏卡片改为等高布局，左侧品类列表与右侧明细列表各自在卡内滚动，「抹零 / 议价 / 合计 / 结算方式 / 确认付款」紧凑成组固定在卡片底部，「确认付款」按钮在 1440×900 首屏内完整露出无需下拉。
- **小程序 `<image>` 图标原生默认尺寸撑破修复**：修复 `sell`（上门收/送到站）顶部方式切换胶囊变成巨大空白框、右侧出现小字「上门收」、纸飞机图标放大占满半屏，以及 `order-detail`（订单详情）拨打/联系/分享按钮图标异常放大的问题。根因是 `.ic-sm` 此前只在 `home.wxss` 和 `mine.wxss` 局部定义，而微信小程序各页 wxss 互相隔离、原生 `<image>` 缺少宽高时默认尺寸为 320×240px；现将 `.ic-xs`（26rpx）与 `.ic-sm`（28rpx）提升为 `app.wxss` 全局样式（已有局部覆盖的页面尺寸保持不变）。
- **截图托架与测试加固**：`qa/mp-harness` 构建基础样式加入与微信原生一致的 `<image>` 默认尺寸模拟（低优先级 `img` 默认宽高，任何显式宽高类可覆盖），让浏览器托架也能提前暴露此类原生差异；新增 `test-image-size-rules.mjs` 静态校验全部页面 36 个 `<image>` 标签的样式类均显式声明宽高，称重台新增桌面工作台容器与滚动区结构测试。

### 设计原理
- 收银称重台是连续作业工具：左右两列像「货架」与「收银小票夹」一样等高对齐、底部固定收款区、内部列表独立滚动，比三列各自高低不一、收款按钮掉到屏幕外更符合桌面作业习惯
- 中间称重区不需要无限拉宽：约束最大内容宽度 1440px 并居中，避免超宽显示器把表单拉成扁长条
- 图标尺寸属于全局基础组件规范，不应依赖某个页面的局部样式文件碰巧定义

### 注意事项
- 纯前端布局与样式修复，无数据库迁移、无接口变更；小程序各页图标在页面已有局部宽高定义时仍沿用原尺寸
- 左侧品类列表与右侧明细列表在内容超过卡片高度时在卡内滚动（鼠标滚轮在列表区域滚动即可），顶部搜索框与底部收款按钮位置固定
- 管理端请 Ctrl+F5 刷新；小程序在微信开发者工具重新编译即可看到正常的上门收/送到站切换胶囊与订单详情小图标

## [0.28.0] - 2026-12-24

### 功能
- **全端位置唯一（去菜单名复读）**：管理端桌面删 7 个业务页（订单看板、称重结算台、今日价目、库存、欠款管理、流水账、系统设置）左上角与菜单同名的大标题及重复副标，原标题栏右侧按钮收进窄工具条（右对齐或保留分段切换）；手机端统一由外壳顶栏（汉堡 + 当前菜单名）承担位置标题，页内不再重复；左栏底部删除不可点的头像/站长身份块，只保留「退出登录」。小程序保留原生导航标题与底部 tabBar 高亮作为唯一位置标识，首页大字品牌块压缩为一行「营业中 · 营业时间」状态行，卖品删「上门收/送到站」下方重复模式句只留切换胶囊。
- **卡片与元素瘦身**：流水账原 8 张 KPI 汇总卡合并成一行 4 格紧凑数字条（今日已付 / 本月卖货收入 / 本月收购已付 / 本月现金净结余），赊账、今日收入、本月还款以次级小标签顺带展示，净结余公式移入悬停提示；首屏可完整露出 9 行流水。删「挂账成本已记支出」小注、筛选栏「时间 / 类型」分组标签；本周无数据时图表收成一行轻提示、不画图例和大空框，空流水列表去掉装饰圆点。库存页三张卡片补齐 16px 等距留白。
- **界面术语全部中文化**：「导出 CSV」改「导出表格」，去掉按钮和提示里的 `CSV` / `UTF-8` /「导出最近 5000 条」字样；历史订单和改期弹窗自定义日期改用自绘日历组件 `DatePicker`（placeholder「开始日期 / 结束日期 / 选择日期」，手输自动格式化），日期报错改「请选完整的年月日 / 请填完整的年月日」；引擎配置供应商文案改「MiniMax / DeepSeek / 关闭 AI（按关键词报价）」，「Key 状态 / API key / LLM」统一改「密钥状态 / AI 密钥 / AI」，报错同步中文；型号候选 chips 收进自绘折叠区「可选型号参考（点一下填入）」，初始收起不刷屏，刷新成功后自动展开；小程序首页「AI 帮您估价查单」改「小助手帮您估价查单」；未知订单状态与未知结算方式兜底不再裸显英文 code（回退「处理中」「线下结算」）。
- **立规防复发**：`docs/design/UI_CONTRACT.md` 新增位置唯一律、零技术术语律、小注准入测试、增量合并优先律 4 条硬规则；新增管理端模板扫描测试与小程序 wxml / `statusMeta` 扫描测试自动拦截回潮。

### 设计原理
- 位置信息只在一个地方说一次：左栏高亮菜单 / 手机外壳顶栏 / 原生导航栏 + tabBar 已清楚告诉用户「我在哪」，页内再写一遍大标题只是占掉首屏高度并制造视觉噪音
- 首屏空间留给核心作业：把 8 张卡片压成 1 条数字带、把低频型号参考折叠起来，用户打开页面第一眼看到的是流水、订单、价格本身，而不是说明文字
- 界面说站长的语言：内部文件格式、编码、接口字段和英文状态码是实现细节，不应暴露给经营者；输入日期交给自绘日历比手敲格式串更省心

### 注意事项
- 本次纯前端展示与文案层调整，无数据库迁移、无接口路径或请求字段变更；后端仅引擎密钥相关报错提示改为中文话术（接口状态码不变）
- 净结余计算口径未变（卖货收入 − 已付收购 + 已收还款），今日已付 = 今日收购支出 − 今日赊账挂账（即当日实付现金）
- 管理端浏览器请按 Ctrl+F5 强制刷新加载新版本；小程序在微信开发者工具中重新编译预览

## [0.27.0] - 2026-12-24

### 功能
- **称重台同品类防呆与已结算单红冲**：称重台再次加入已在明细中的品类时弹出内联 `DupBar`（累加为 X kg / 覆盖改重 / 取消），回填编辑不触发；已结算回执（桌面与手机）、订单「今日已完成」卡与历史单均提供「红冲」，填快捷原因或手输原因（至少 2 字）后调 `POST /api/settlements/{id}/void`：等额反向出库流水回冲库存，原结算行 `voided_at` 留痕并从今日汇总、台账支出与欠款流水中排除（不新增 `credit` 还款流水），赊账 `debit` 流水同步标记 `voided_at`；关联上门/送到单退回 `accepted` 重新待称重，散客单标记取消。已部分还款导致冲销后欠款为负时返回 422 且不改动任何数据；混装批次单拦截提示去库存页核对。
- **小程序估重松绑**：新增可点击实物参照卡（报纸箱约 12kg、塑料瓶一袋约 6kg、旧空调挂机约 1 台，点按自动勾选填入并切回全部 tab）；新增「师傅上门看货 / 到站现场称重」自绘开关，开启后按重项不填估重也可提交（`estimate_pending: true`、未估重项只传 `category_id`），底栏与订单列表/详情显示「按实称为准 / 现场定价 / 待称」，管理端称重台载入该单时跳过未称项并提示「待实称」名单。
- **欠款账龄与催款文案复制**：欠款客户列表支持「按余额 / 按天数」排序切换、账龄徽标（≥30 天琥珀、≥60 天红标）与客户电话旁一键「复制账单」文案（含未结总额与最近 4 笔挂账明细，`navigator.clipboard` 失败自动降级 `execCommand` 兼容局域网 HTTP）。
- **管理端自助修改登录密码**：设置新增第 4 个真实 Tab「账号安全」（当前密码 / 新密码 / 确认新密码），后端 `POST /api/admin/auth/change-password` 校验旧密码（限流、防与旧密码相同或首尾空格），PBKDF2-SHA256（200,000 轮）哈希存 `site_settings.admin_password_hash`，`admin_pwd_ver` 自增使全部旧会话 token 立即 401（静态 `X-Admin-Token` 保留给脚本），成功后前端清会话并跳登录页显示「密码已修改，请用新密码登录」。
- **双端 UI 去冗余**：按用户 4 条原则精简重复副标、口径说明与重复提示——称重台删底部付款脚注、议价 label 去后缀、混装删长句与 ①②③ 引导步骤卡；欠款删顶栏副标、KPI 副行并压缩空态说明；设置删顶栏副标与模型 hint/双段 help；订单删与 Tab 重复副标并修复免估重明细显示 `nullkg` 隐患；流水副标与现金公式精简；小程序卖废品模式说明缩为一行短语、删步进操作提示、实物参考改可点卡、合并送到站第 2 步重复提示并删上门重复核销码说明；「我的」删结算记录旁重复标签与页脚重复说明。

### 设计原理
- 纠错不靠改历史数字而靠可追溯红冲：原结算与欠款行保留留痕但排除在全部经营口径之外，三账（台账/库存/欠款）自动回冲且并发安全（行锁 + advisory 锁 + 先算后改）
- 估重是居民的预估困难点：参照卡把「不知道几公斤」转成一次点按，免估重把「估不准」直接交给师傅现场称重，双路径都不牺牲后端明细完整性
- 密码自助修改必须让已签发凭证同步失效：用版本号 `admin_pwd_ver` 写入会话 `sub` 并逐请求比对，无需引入服务端会话表

### 注意事项
- 上线前须执行 `alembic upgrade head`（head `d7f1a2b3c4d5`，为 `settlements`/`credit_records` 加 `voided_at` 等列并为 `site_settings` 加 `admin_password_hash`、`admin_pwd_ver`）
- 数据库一旦设置过自助密码，`admin_password_hash` 优先于 `.env` 的 `ADMIN_PASSWORD`；若要回退 env 口令需清空该列并将 `admin_pwd_ver` 归 0 后重启 uvicorn
- 混装批次关联结算不可直接红冲，避免混装暂存库存与拆包进度错位；已在库存页拆包的请先按业务核对

## [0.26.1-ux-fixes] - 2026-12-24

### 功能
- **小程序上门收 / 送到站页面区分与两步体验修正**：修复两个首页入口进入后除分段高亮外几乎一样、第 2 步标题都叫「确认预约」的问题——`mode=door` / `mode=station` 分别下发原生导航标题「上门收 / 送到站」、分段下方当前模式说明、底栏动态文案「下一步：预约上门 › / 下一步：到站信息 ›」；第 2 步标题为「确认上门预约 / 确认送到站」，新增顶部操作条「‹ 上一步改选品（已选 N 项）」（返回保留勾选与已填重量）与就地方式切换胶囊；选中态图标修复（送到站误用导航箭头白图标改回新生成的白秤 `icons.scaleWhite`）；步进器由 88rpx 高大块紧凑化为 64rpx（`::after` 外扩纵向热区）；送到站第 2 步拆为「站点信息卡」与「联系与备注卡」，站点地址为空时显示明确提示而非空白；禁用时段改实色浅底（去 `opacity: 0.65`）、禁用按钮去 `opacity: 0.7` 改实色 `#5A7A63`。
- **小程序「我的」地址新增/编辑表单与资料编辑按钮重排**：地址表单加标题（新增地址 / 编辑地址）、左右内缩 `28rpx` 与卡片标题对齐（修复卡片自身横向 padding 为 0 导致表单通栏贴边外凸的问题），电话提示与按钮内边距统一，`box-sizing: border-box` 补齐；「取消 / 保存」由右下角两个 160rpx 窄按钮改为等宽撑满双按钮（与「一键拨打 / 地图导航」同语言），保存中禁用态改实色不透明；编辑资料区加「编辑资料」标题。
- **管理端设置页改真实 Tab 选项卡**：原顶部 3 个胶囊是滚动锚点、下方三个 section 同时平铺（用户质疑「为什么不做成 tab 选项卡切换」），改为 `role="tablist"` 真实 Tab（站点信息 / 品类管理 / 引擎配置），一次只显示当前面板，支持 ArrowLeft/ArrowRight 键盘切换；站点信息改首行双列（站点名称/营业时间）+ 地址、电话跨行通栏，输入框右边缘对齐、提示文字对齐输入框左缘。
- **流水账自绘日历组件 DatePicker**：新建 `admin/src/components/DatePicker.vue`（零第三方依赖、自绘月历弹层、周一开头、今日描边、选中松绿实底、上/下月切换、「今天」「清空」快捷键、手输 `YYYY-MM-DD` 与 8 位数字掩码自动补横线、Esc/点击外部关闭、`align="right"` 防右侧溢出，不用原生 `type=date`）；接入流水账开始/结束日期（日历点选即触发区间查询，另保留「查询」按钮）；顶栏移除挤在按钮旁的「12月24日」文本，按钮统一间距放在 `.head-right`。
- **称重台与欠款管理布局按 Golden a5/a7 紧凑对齐**：称重台桌面中栏改紧凑结构（品名+按重/按件徽标居左、今日单价居右；「实际称重输入 / Enter 加入明细」提示与大号输入框同框；`-1 / -0.5 / +0.5 / +1` 步进与手改单价同行；「本行金额 ¥xx」与「加入明细」按钮左右同行），今日已结单数与已付金额提至顶栏副标、删除桌面品类右下卡重复的今日摘要行、收紧品类行高。欠款管理 3 张 KPI 改横向「左标签右大数」紧凑卡；0 欠款客户由左右两张高度不齐且重复文案的空卡合并为单张通栏空态引导卡（圆形「账」徽标+标题+说明+去称重结算台按钮）；有客户时搜索框收窄至 240px 与卡标题同行并加列表表头；禁用导出按钮改浅灰白柔和样式。

### 设计原理
- 入口语义必须贯穿全流程：从首页点「上门收」还是「送到站」，用户应在导航标题、首屏提示、底部动作和第 2 步确认页连续感知当前业务类型，而不是到了第 2 步才看到差异
- 选项卡应只渲染可见内容（`v-show` 控制显隐、DOM 保留表单状态），日期区间属于典型的日历点选场景，不能只给纯文本输入框让用户手敲格式
- 表单按钮与容器内边距跟随页面既有栅格（卡片内容沟槽 28rpx、通栏双按钮），不另起孤岛样式

### 注意事项
- 设置页改用 `v-show` 切面板，非激活面板保留挂载状态（切回不丢未提交输入），测试断言显隐请用元素内联 `style.display` 或浏览器真实可见性
- 微信小程序原生画面需在微信开发者工具重新编译后生效；当前本机微信开发者工具 CLI 服务端口关闭，开启「设置 → 安全设置 → 服务端口」后可用 `miniprogram-automator` 直连模拟器补拍原生截图

## [0.26.0-ux-fixes] - 2026-12-23

### 功能
- **开发库测试假数据物理备份后清理**：先用 `scripts/db/backup-postgres.ps1` 做完整物理备份（`C:\Work\backups\waste-recycling\...\waste_recycling_2cf0e22937a70594_20261223_172307.dump`，65K，`pg_restore` 完整解码校验通过），单事务清理 4 笔测试卖货（¥1,850×4=¥7,400）、20 条 12月2–3日测试调价日志与 1 张测试订单（含明细），保留用户本人真实微信 openid 账号；清理后 `orders=0 / sales=0 / price_change_logs=0` 等经营表归零，后续全部测试与截图改在一次性隔离临时库进行，不往开发库塞数据
- **小程序 UX 与排版全量修复**：
  - 首页紧凑首屏：压缩品牌行/横幅/价格卡与站点卡间距，6 个分类胶囊白底细描边单行排列不贴右缘，首屏完整露出「送站/上门收」按钮；站点地址为空时不渲染空括号
  - 卖废品：「全部」tab 按大类插入分组标题行；勾选计数改为按已勾选品类计，未填估重项在已选胶囊显示「待填」，点下一步精准报「请填写「xx」的估重」；删除顶部大红错误卡、字段下重复红字与 Toast 叠加，改为底栏上方单一内联可关闭错误条（`role="alert"`，× 关闭钮用 `::after` 外扩 88rpx 触控热区），不再遮挡备注框；分类胶囊自动折行不裁切右侧
  - 订单列表/详情：状态 tab 文案统一不带不对称计数角标，已取消卡片改白底圆角卡；详情卡片紧凑化，结算 hero 合并单行「结算时间 · 按当日价目结算」，取消态底部改为「联系站长 / 再卖一单」替代误导性「联系站长改期」，所有固定底栏加 `env(safe-area-inset-bottom)` 避让 iPhone Home 横条，离屏导出 canvas 改 `opacity:0` 避免负坐标穿透
  - 我的：0 欠款不再显示绿色 `¥0.00`，只留「往来明细 ›」入口；有欠款金额与开关横排；卡片内边距收紧
  - 问一问：底部输入栏加 safe-area 底垫；全局 `page` 加 `text-size-adjust: 100%` 防字体放大破版
- **管理端第一批问题修复**：
  - 今日价目：吸底保存条改为 `v-if` 仅有未保存修改时出现（修掉首屏遮挡「旧空调」行），修改行浅绿底 `#e6f0e8` + 松绿左竖条；徽记改「今日沿用/今日价已更新 M月D日 · 改价即生效」；单位列精简为 `元/kg`；调价记录新增全部/涨价/降价筛选、品类名关键字、每页 10 条分页与「共 X 条 · 当前显示 Y 条」计数
  - 设置页：后端 `CategoryOut` 新增 `is_system` 字段（`name == 混装暂存`），系统内置行只显示「系统内置」标签不提供删除/编辑；删除按钮可点态柔和红描边、禁用态中性灰（`opacity:1`）；大类行浅底圆角加粗与子行区分；`.site-input` 实边框 40px 高；「站点信息」移到「品类管理」上方并加顶部分区锚点跳转；彻底清除 `ElMessage` 改内联 `.settings-notice` 状态条（含自绘关闭钮）；引擎区去掉「119 元 token 套餐」等字样、自绘 radio 圆点、「自动跟随最新」开启态改松绿
  - 称重台优惠金额：优惠/混装优惠输入实时过滤非数字与多余小数点、最多两位小数（杜绝 `37.019999999999996` 长尾巴进入模型），失焦自动格式化两位小数（`5`→`5.00`，空串保留）
- **管理端第二批视觉与交互修复**：
  - 库存、流水、设置三页统一批准 Golden 圆角卡片语言（`.d-topbar` 20px 标题 + 副标、去全宽双黑线、KPI 圆角卡、区块 `.d-card`）；库存品类自绘 listbox 外观与筛选按钮统一，流水「记一笔卖货」去黑粗框
  - 称重台：抹零 chips 分「抹零金额」与「议价说明（只记备注不改金额）」两组小标题、议价 chip 支持选中高亮与再点取消；去掉右上重复的「今日已付」胶囊；`.tb-row.disc` 零优惠不显示；混装模式副标题按模式切换、手机确认按钮统一为「确认付款」、空输入不显示 `¥0.00` 假明细与假参考均价并展示 3 步引导卡；`ui.css` 禁用主按钮改实色 `#5A7A63`（白字对比 4.77:1）；手机称重去掉重复的 12 格常用品层保留全品类横滑+大类过滤+搜索，横滑带右渐隐与两位小数价格，支付栏上方放常驻客户姓名/手机号卡（赊账红字提示填手机号）
  - 订单看板/历史：H1 固定「订单看板」且 tab 位置锁死不随切换跳动；订单号完整显示不再 `R···`；去掉时段旁 23px 小「设时间」胶囊只留底部「改时间」；「取消」改 `d-btn-danger-o` 警示描边；KPI 第 4 格行数与前 3 格一致；历史「客户与电话」双 `—` 合并一行「未留联系方式」；起止日期 `type="text"` 自绘 8 位数字掩码（`20261209`→`2026-12-09`）+ 手写日历 SVG；分页按钮加深加边框；改期弹窗（`ReslotModal.vue`）收敛单一日期源（手动输入 `20261228` 掩码为 `2026-12-28` 且快捷卡高亮自动取消）与时段列表圆角描边卡片外框
  - 流水与欠款：汇总卡明确分「今日现金 / 本月汇总」并附现金净结余口径注；时间组与类型组各自独立圆角分段框、手机折行不跑出框外；底部「本周收支」图柱条全宽均匀铺开、横轴标签改 HTML 12px 真实字号（不再随 SVG viewBox 拉伸放大）、图例改主题色、0 数据显「本周暂无收支流水」空态；「查询」松绿主按钮与分页按钮统一圆角、禁用态不透明；手机流水时间列不折行、摘要最多 2 行、金额右对齐；欠款 0 客户右栏改引导卡（附去称重结算台按钮）且禁用「导出欠款表」（浅灰实底 `#E4E8E1` 深灰字）并给「去称重结算台」引导、手机未选客户不显示右侧空卡

### 设计原理
- 修复优先消除「首屏遮挡与信息误导」：吸底浮层只在产生待办（未保存修改）时出现，勾选计数与待填提示同一口径，能用字段本身说清的校验不再三处（顶部卡、toast、字段红字）重复轰炸用户
- 系统内置保护显式化：后端直接下发 `is_system` 布尔值，前端无需靠猜名称或点了被 422 拒绝才知道「混装暂存」不可删，前后端语义同源
- 视觉仍在已批准 `dir-1-liubai-trust` / `polish-v1` Golden 框架内收敛，不另起方向、不引入新依赖与原生控件外观

### 注意事项
- 小程序测试默认基线为 `MOCK_LOGIN: true` + `http://localhost:8000`；本机联调 `miniprogram/config.js` 保持用户本地局域网 IP 与真实登录配置，运行 mjs 测试时请用临时替换后还原的方式，不要把本机联调 IP 提交进仓库
- `CategoryOut.is_system` 为后端新增只读字段（默认 `False`），无数据库迁移、旧前端忽略该字段即可兼容
- 验收结果（本刀不启用任何审查脚本，只看测试+构建+截图）：后端 pytest 272 passed（隔离临时库）、管理端 vitest 16 文件 128 passed、`vite build` 通过且产物不含任何 token/AppID、小程序 18 个 mjs + `check-structure.mjs` 共 19/19 通过；小程序 18 组场景（375/390）与管理端 23 组场景（1440/390）全部 0 横向溢出、0 `<12px` 文字、0 原生 select/number/search、0 pageerror；非 tab 底栏代入 34px 安全区后子控件底边 680 < Home 顶 690；截图前后开发库 9 张业务表行数均为 0 变化；12 个 U1（小程序 4 + 管理端 8，含新登记 `admin-orders-u1`）全部 `ui check --phase close` 通过并 `closed`（报告与截图见 `docs/design/qa/`）

## [0.25.0-business-loop] - 2026-12-23

### 功能
- **赊账欠款闭环**：
  - 管理端新增 `/credits`「欠款管理」页（Golden a7，侧栏菜单配手写 `wallet` 图标 + 当前欠款客户数赭色角标）：3 张汇总卡（当前挂账总额/有欠款客户/本月已收还款）、按余额降序客户列表（姓名/3-4-4 电话/最近挂账时间/余额，支持姓名手机号搜索）、右侧往来账本（当前欠款徽标、复制号码、暖赭底「记还款」卡：金额/全部结清 chip/自绘 `role="radio"` 微信收到或现金收到/超还内联报错禁用提交/实时剩余欠款、倒序流水「赊账挂账」赭徽 `+¥` 与「还款销账」松绿徽 `-¥` 及每笔后余额），「导出欠款表」走带鉴权 axios blob CSV（`GET /api/admin/credits/export.csv`）
  - 后端 `server/app/routers/credits.py`：`GET /api/admin/credits`、`GET /api/admin/credits/{customer_key}/records`、`POST /api/admin/credits/repay`（写 `credit_records(kind="credit")`，超额 422「还款金额超过当前欠款」，同事务 `pg_advisory_xact_lock` 串行化同客户并发还款 + 幂等键防重）、居民端 `GET /api/credits/mine`
  - 称重台 `DeskView.vue` 开放「赊账挂账」支付方式（散客强制 11 位手机号），挂账回执「已挂账（赊账未付）」；小程序「我的」新增「我的欠款」卡（可展开往来明细，明示「仅作核对展示，不支持线上付款」「请与站长线下结清」）
- **台账口径清晰化（`ledger.py` / `LedgerView.vue`）**：赊账发生仍记 `kind="expense"` + `method="credit"`，行标赭色「赊账未付」徽标；还款单列 `kind="repay"`「还款销账」，既不计入卖货收入也不重复计收购支出；新增 `kind=credit` 筛选与 5 格现金口径条（本月卖货收入、收购已付现金+微信、本月赊账挂账、本月还款销账、现金净结余 `month_cash_net = month_income - month_paid + month_repay`）及底部口径说明
- **混装统货一口价收购与拆包分拣（`mixed_batches.py` / 称重台混装模式 / 库存批次抽屉）**：
  - 称重台新增顶栏胶囊模式开关「按品类称重 / 混装一口价」（桌面与手机端同步）：只需总重 kg + 一口价金额 + 抹零 + 付款方式，`OrderItem.amount` 精确存一口价原价（不反算单价乘法避免分差），参考均价仅展示；后端 `POST /api/admin/mixed-batches` 写精确金额、Settlement、库存「混装暂存」入库与欠款（赊账方式时）
  - 库存页新增「混装暂存批次」区块（筛选全部/分拣中/已完结、进度条、已拆/总重/剩余/损耗与「拆包分拣」按钮）及右侧 470px 拆包抽屉（Golden a8）：三格统计、动态品类行（自绘 `role="listbox"` 完整键盘 ArrowUp/Down/Enter/Escape/focusout，排除按件与「混装暂存」）、超拆禁用与 `role="alert"` 报错、尾差 `0.01~0.5kg` 可勾选按损耗完结（`close_remaining`，损耗写暂存出库不留幽灵库存）
  - 新增迁移 `c9e1f2a3b4c5`（`mixed_batch_sorts` 拆包记录与幂等键表）；`POST /api/admin/mixed-batches/{id}/sort` 行锁批次并校验累计拆出 ≤ 剩余重量，同事务写暂存 `out` 与各真实品类 `in`（非损耗部分库存总重严格守恒），归零自动结批
- **80mm 小票打印**：新增 `admin/src/components/ReceiptPaper.vue`（304px 热敏小票版式：店名/副标/地址电话/单号/日期/核对码/明细/原价/非零抹零/实付或赊账应付大字/结算方式/欠款提示）；桌面与手机回执均加「打印 80mm 小票」按钮与预览，配套 `ui.css` `@media print`（`@page { size: 80mm 240mm; margin: 4mm }`，隐藏后台外壳仅输出 72mm 打印区）；`resetOrder` 复位结算方式避免下一单默认误挂账
- **微信订阅服务通知闭环**：
  - 后端 `services/notify.py` 与既有触发点贯通：接单 `accept`、改期 `reslot`、结算完成 `done` 在订单事务提交后调用；模板 ID 只从 `.env` `WECHAT_TPL_ACCEPT/WECHAT_TPL_RESLOT/WECHAT_TPL_DONE` 读取（空则写 `notification_logs(status="skipped")` 不外呼）；access_token 内存缓存（提前 300s 过期），消息字段 `thing1`（标题≤20字）/`character_string2`（订单号≤32字符）/`thing3`（说明≤20字）；按 `push_subscriptions` 用户额度发放（成功扣减、43101 未订阅清零，异常全捕获不影响订单主事务），`notification_logs` 防重复发送
  - 模板 ID 经 `GET /api/site` 非空下发；小程序 `utils/notify.js` 封装 `requestSubscribe`（未配置模板直接 resolve 不调 wx API；否则在 tap 同步栈内调 `wx.requestSubscribeMessage`，统计 `accept` 项并上报 `POST /api/notify/subscribe` `{results}` 累加额度）；订单详情页在 `canNotify` 为真时显示「微信进度提醒 · 开启提醒」卡片并给 Toast 结果反馈

### 设计原理
- 赊账采购成本在发生时记支出、还款属旧债清偿单列 `repay` 且只计入现金净结余，兼顾「货物已收」与「现金未出/已回」两套真实经营口径，杜绝还款重复计收购或把赊账当已收现金
- 混装一口价直接落 `OrderItem.amount` 精确原价，参考均价只做展示不反算乘法，从根上消除「总额÷重量四舍五入后再乘回去差一分钱」问题；拆包只迁移库存品类归属（损耗明示出库），复用既有三账同源结构
- 订阅消息严格遵守微信平台「用户 tap 同步触发授权」与「一次授权一条额度」规则，未配模板时两端同时静默降级（后端记 skipped、前端不渲染入口），开发期零外呼腾讯接口

### 注意事项
- 订阅模板需在微信公众平台申请包含 `thing1`、`character_string2`、`thing3` 三个关键词的模板，并将模板 ID 填入服务器 `.env` 的 `WECHAT_TPL_ACCEPT` / `WECHAT_TPL_RESLOT` / `WECHAT_TPL_DONE` 后重启后端；未配置时「开启提醒」按钮自动隐藏、后端自动跳过发送
- 用户拒绝授权不报错、不扣额度；`MOCK_LOGIN_ENABLED=false` 的真实微信登录要求微信开发者工具本地设置勾选「不校验合法域名…」（局域网 HTTP 调试）或正式环境 HTTPS 已备案域名
- 小票打印依赖系统浏览器打印对话框选择 80mm 热敏打印机与对应纸张规格；代码不含微信线上收付款，赊账结清全部线下进行
- 本刀不启用任何审查脚本，验收仅依据全量测试、隔离全链路 verify 与双端真实截图 Visual QA/accessibility（6 个 U1 任务全部 `ui check --phase close` 通过并 closed）

## [0.24.0-admin-golden] - 2026-12-23

### 功能
- **真密码登录页与前端会话准入**：新增自绘 `admin/src/views/LoginView.vue`（对齐批准 Golden a1：左侧纸箱主图+品牌动态站点名与地址营业时间、右侧密码卡、密码眼睛切换、401 错误常驻 `.login-error[role="alert"]` 透传后端中文 detail、「登录状态保持 12 小时 / 连续输错将临时锁定」）；路由 `/login` 与全局 `beforeEach` 守卫（未登录跳 `/login?redirect=...`，拒绝 `//` 开放重定向）；axios 请求拦截器从 `sessionStorage("admin_session")` 读取会话写入 `X-Admin-Token`，非登录接口 401 清会话跳登录页（带防循环回调）；侧栏底部「退出登录」二次确认弹窗后调 `/logout` 并回 `/login`；**彻底移除构建期 `VITE_ADMIN_TOKEN`** 并卸载 `element-plus`（主 bundle 降至约 168.7 kB / gzip 64.7 kB）
- **侧栏 ≤960px 抽屉与自绘图标**：平板/手机收为汉堡按钮触发的抽屉侧栏，支持遮罩点击关闭、Esc 关闭、路由跳转自动收起与动态 `aria-label`；品牌名动态取 `/api/site` 站点名，图标全部手写内联 SVG（零第三方图标库）；侧栏底部不伪造站长姓名（显示「站长 / 站点名」）
- **订单看板与历史查询（`OrdersView.vue`）**：类型徽标、明细摘要、3-4-4 格式化大字手机号 + 复制（clipboard 拒绝自动降级 `execCommand` 并给真实反馈）+ `tel:` 拨打、备注高亮块、6 位核销码、结构化预约时段与逾期红标置顶；缺失时段显示「未约时段 / 设时间」；改期改为自绘 `ReslotModal`（今天/明天/后天快捷 + 日期输入 + 键盘可达 listbox 跳过已过时段，`aria-activedescendant` 同步，Esc 关闭），废除 `SLOT_CYCLE` 循环跳档；顶部「看板视图 / 历史订单」tab 支持状态 chips、关键字、起止日期、分页、详情就地展开、去称重结算与 CSV 导出（axios blob 带鉴权头下载）；取消弹窗明示「站长取消不会自动发送微信通知给客户」；完成卡显示「抹零 ¥X」
- **称重结算台（`DeskView.vue`）**：桌面三栏对齐 Golden a5——左选品搜索与列表、中称重浅底圆角输入盒（`type="text" inputmode="decimal"` 无原生 spinner、`-0.5/+0.5` 或 `-1/+1` 步进、可改单价、实时本行金额、「加入明细」）+ 客户信息卡（关联预约单自绘 listbox 直接换单、称呼、电话复制、核销码、地址、备注）、右本单明细 + 抹零胶囊 chips（抹到整元/¥0.5/¥1，覆盖不叠加）+ 手填优惠 + 议价说明 chips 与文本（提交 `discount_amount` 与 `remark`）+ 实时原价/抹零/实付 + 自绘支付方式圆点 + 主按钮「确认付款」；入账回执展示「已付款给居民 / 已入账」及原价、抹零优惠、议价说明、实付与「再开一单」；保留幂等键一单一键、`billLocked` 结果未明锁单、预载订单失败禁止降级散客结算、4xx 不锁单等账本安全不变量；**手机 ≤768px 专用单流布局**（顶部搜索+大类胶囊+常用品横滑+品类网格 → 大号输入+44px 步进按钮 → 客户卡 → 可展开明细抹零抽屉 → 底部固定「明细(N)·实付」与「确认付款」栏）；刀 4 不放「赊账挂账」按钮（留刀 5）
- **今日价目（`PricesView.vue`）**：取消逐行弹窗与「发布今日价目」按钮，改单表行内 `type="text" inputmode="decimal"` 直接改价、变更行浅绿底 `.row-mod` 与「● 已修改待保存」状态，底部吸底浮动栏「已修改 N 项 + 放弃修改 + 保存全部修改（N）」一次提交变更项至 `PUT /api/prices/today`；顶栏「当前执行 M月D日 价目」（读 `effective_date`）与「按昨日价填入」（只填草稿不调接口）；成功/失败改内联 `role="status"`/`role="alert"` 状态条替代 `ElMessage`；手机 390 改卡片列表编辑 + 吸底保存栏
- **设置精准修改（`SettingsView.vue`）**：大类与子品类行操作统一 `.cat-op-btn`（36px/64px）与红字描边 `.cat-del-btn`；品类 `unit` 编辑（按重只读 kg，按件自绘 listbox 选台/个/件/只/捆或自填 ≤4 字，支持键盘展开/选择/Esc）；LLM 主/备模型 placeholder「默认（自动选择）」+ 下方常驻说明、「自动跟随最新」nowrap、「刷新可选模型」与「保存引擎配置」严格同高 44px 主次分明；站点电话下提示「填后小程序端可一键拨打」；清除 `ElMessage` 与 `v-loading`
- **后端配套小接口**：`BoardOrderOut` 增加 `settle_method`、`settled_at` 并允许 `settled_amount` 为 null（修掉旧 `"None"` 字符串隐患）；新增 `GET /api/admin/orders/export.csv`（需管理鉴权、上限 5000 行、UTF-8 BOM 中文表头、`=+-@` 开头单元格加 `'` 前缀防公式注入），历史筛选条件抽取 `_history_conditions` 复用
- **长期维护实拍托架 `qa/admin-harness/`**：`run_admin_qa.py`（venv 运行，进程内建 `waste_recycling_verify_*` 临时库，持令牌/OID 所有权并在 `finally` 回收自起 uvicorn 与销毁临时库）+ `capture.py`（系统 Python Playwright 实拍 1440×900 与 390×844 共 27 张截图与 `admin-harness-result.json` 实测指标，并核对开发库四张业务表行数前后零变化）

### 设计原理
- 视觉严格对齐已批准 `polish-v1` Golden（管理端 a1/a2/a3/a4/a5/a6 与 am 原则），同时保持「诚实数据与边界」：不放假姓名、不写刀 5 才实现的欠款/混装/微信通知/小票假入口；有意差异（手机明细抽屉替代平铺、价目页单位用只读标签、改期文案只承诺同步看板不承诺微信推送）全部写入 `visual-qa.md` 登记
- 两轮「看图 → 修 → 再拍」打磨闭环：修掉 `--r-pill` CSS 变量未定义导致胶囊 chip 变直角的隐藏问题、看板月份 `getMonth()` 漏 `+1`、改期弹窗在傍晚仅剩一档可约时键盘测试假失败、保存栏沉底需长滚、`.mini-btn` 后写覆盖 44px 高度、Ledger 固定列宽导致手机 458px 横向溢出、Inventory 汇总标签折字与 11px 小字

### 注意事项
- 管理端登录态存于 `sessionStorage`（关闭标签页即失效，不落 localStorage）；会话过期或服务端轮换 `SESSION_SECRET` 后任意接口 401 会自动清态回登录页
- 局域网 `http://<IP>` 非安全上下文下浏览器可能拒绝 `navigator.clipboard`：称重台与看板均已内置 `execCommand` 降级，若仍被拒绝会显示「请长按或选中复制」而不虚报已复制
- 本刀验证：管理端 `vitest` **103 passed**（12 文件，新增剪贴板降级与月份回归用例）、`npm run build` 通过且 `dist` 产物 grep 不含 `VITE_ADMIN_TOKEN`/`dev-admin-token`；后端 `pytest` **261 passed**（基线 `pytest-test-baseline.txt` 同步至 261）；小程序 18 个 `.mjs` 全 PASS；隔离 `verify-orders.sh` 输出 `ORDERS SLICE VERIFICATION PASSED`；5 个 U1 任务（`admin-login-u1`、`admin-desk-u1`、`prices-admin-u1`、`settings-u1`、`settings-llm-u1`）`ui check --phase close` 全部 `passed=True` 并置 `closed`

## [0.23.0-miniprogram-golden] - 2026-12-23

### 功能
- **小程序 7 个页面按用户批准的 `design-demos/polish-v1/`（第 5 轮精修稿，提交 `37aee11`）Golden 全面落地**：`home`/`sell`/`ask`/`orders`/`order-detail`/`mine`/`login` 四件套（js/wxml/wxss/json）统一纸感精工 2.0（纸白 `#FAFAF7`、松绿 `#2F5D3A`、主按钮 165° 松绿微渐变、圆角梯度 token `--r-xs..--r-lg`、衬线仅金额与品牌字），保留原生导航栏与原生 tabBar（6 个自绘 PNG 图标 `miniprogram/assets/tabbar/`），`UI_VISUAL_BASELINE.json` 与 `dir-1` baseline 不动；图标全部纯手写内联 SVG，零第三方图标库、零 emoji 图标
- **首页 m1**：窄品牌头 + 120rpx 质感横幅 + 今日价目两列宫格（真实 `12月23日 已更新 / 沿用 M月D日 价目` 徽标、serif 两位小数价格、真实涨跌 ▲/▼/平，默认展示前 6 项并支持「查看全部 N 项」展开与胶囊大类切换横滑不折行）+ 问一问醒目入口卡 + 送到站拨打/导航双按钮 + 底部「上门收/送到站」固定主次按钮（46px 高）；`onShow` 仅 1 个 `/api/prices/today` 请求并保留 `_reqSeq` 竞态闸
- **两步下单 m2/m3/m4**：第 1 步上门收/送到站分段 + 分类胶囊 + 勾选与 `0.5` 步进器/直输重量 + 已选横滑 chips（点 × 直删不反加）与实时预估总价；第 2 步确认预约（地址簿下拉自动拆出联系人与手机号、微信整段地址「一键粘贴」自动拆手机号/姓名/地址、预约三日期盒 × 三档时段——已过时段灰化不可选且不盲选、联系人/11 位手机号独立栏、备注 ≤200 字）；手机号缺失/格式错、地址缺失、时段已过及服务端 422 均在页面顶部常驻错误 banner、字段红框红字与底部固定栏上方摘要三处持久展示并滚至可见处（toast 只作辅助摘要），成功提交 `type/slot_date/time_slot/contact_name/contact_phone/remark/items` 后跳订单页
- **问一问 m5**：统一导航标题「问一问」，静态欢迎气泡（不编涨跌幅、明示当前价目日期）+ 推荐问题 chips 点击即发；草稿卡严格三键 `sell_prefill` 预填跳下单；查单展示后端新增 `order_card` 结构化字段卡片（单号/状态徽标/时段/核销码/金额，点击跳详情）；域外回复带 `out_of_domain` 布尔字段（后端 `engine.py`/`ChatOut` 新增）并在气泡下展示「去上门收/去送到站」可点快捷按钮
- **订单列表 m6 与详情 m7/m8**：列表四个分段 tab（全部/进行中 N/已完成/已取消）调 `/api/orders/mine` 的 `status` 与 `page/page_size` 并支持触底分页，保留已取消单（紧凑灰行不显金额），空态带「去卖废品」可点按钮，取消有 `showModal` 确认；详情含真实核销码 6 格大字（点击复制）+ 手机尾号提示、`created_at/accepted_at/done_at/cancelled_at` 真实时间轴、站长电话实时拉取 `/api/site` 一键拨打、单行单次 `qty × ¥price`、已完成展示明细原价/抹零 `discount_amount` 与实收金额、电子结算单纸面预览与「保存结算单图片」canvas 本地绘制（`utils/receipt-image.js` 纯函数）→ `canvasToTempFilePath` → `saveImageToPhotosAlbum`（相册拒绝引导 `wx.openSetting` 授权后重试）；完成后不显示已完成使命的核对码卡
- **我的 m9 与登录 m10**：我的页真实昵称/手机号读写（`PUT /api/user/profile`）、地址簿分字段增改删（编辑/删除图标热区 88rpx=44px、删除二次确认）、联系站点一键拨打/导航与电话地址可复制、全宽「退出登录」确认后 `clearLogin()` 回登录页；登录页纸板参考价取公开 `/api/prices/today`（不写死），登录失败在页面内展示常驻 `.err-card`（服务端中文 `detail`）与「重新登录」按钮，不用瞬时 toast；`utils/request.js` 在 mock 401 时清失效 mock token 并 reject 明确中文原因
- **长期截图 QA 托架 `qa/mp-harness/`**：`build_runtime.py`/`runtime.js` 在浏览器跑真实 WXML/WXSS/JS（精确模拟原生栏与 fixed 底栏相对原生 tabBar 的位置），`seed_demo.py`+`serve.py`+`capture.py` 一键建删隔离临时库、独立临时端口 uvicorn、真实 HTTP 造数、Playwright DOM 交互驱动 375×812 截图并自动输出布局/字号/热区实测 JSON

### 设计原理
- 严格先出 Golden 获批再改 UI：所有页面沿用已批准纸感精修方向与色板 token，不写死虚构人名/参考价/欠款数字，未实现的功能（订阅授权、欠款卡）宁缺不放假按钮
- 表单校验错误「常驻可视 + 滚到位置」替代一闪而过的 toast，降低中老年居民漏看报错的概率；服务端 `detail` 直接透传到常驻错误条保证前后端同一口径
- 截图证据全部来自真实前端代码 + 隔离临时库真实后端 API（绝不连开发库 8000），托架脚本移入 `qa/mp-harness/` 长期维护并 gitignore 其 `dist/` 构建产物

### 注意事项
- 刀 5（0.25.0）待接项：订单详情「开启微信提醒」按钮（需 `wx.requestSubscribeMessage` 与模板 ID）与「我的欠款」余额卡（需赊账台账查询接口）当前均只留注释位置，不放无响应假按钮或演示欠款假数据
- 已登录用户打开登录页会 `reLaunch` 回首页；mock 开发模式下退出登录后回登录页点「微信一键登录」会重新生成新的 mock 身份（与真实微信账号登录语义区分）
- 验收按用户铁令只看功能测试 + 构建 + 真实截图/Visual QA/accessibility 证据，未运行任何 review/Codex 复审：pytest **259 passed**（与基线 259 完全一致）、小程序全部 **22 个 `test-*.mjs`** 与 `check-structure.mjs` 通过（`70-test-suites.sh` 改为循环执行全部 `test-*.mjs`，不再漏跑新增测试）、管理端 `npm test`（8 文件 79 用例）与 `npm run build` 通过、隔离 `verify-orders.sh` 通过；5 个 U1 任务（`mp-home-u1`、`mp-order-flow-u1`、`ask-u1`、`mine-u1`、`mp-login-u1`）`ui check --phase close` 全部 `passed=True`

## [0.22.0-backend-foundation] - 2026-12-23

### 功能
- **手写 Alembic 迁移 `b7c2d8e4f901`（完整可逆 downgrade）**：`addresses` 加 `contact_name`/`phone`（存量 `contact` 正则拆手机号回填）；`categories` 加 `unit`（weight→`kg`、unit→`台`）；`orders` 加 `slot_date`、`verify_code`（6 位核销码）、`contact_name`、`contact_phone`、`remark`、`accepted_at`/`done_at`/`cancelled_at` 及 `verify_code`/`slot_date` 索引；`settlements` 加 `gross_amount`（回填 `=amount`）/`discount_amount`/`remark`；`users.phone` 普通索引；新增 `credit_records`、`mixed_batches`、`mixed_batch_items`、`push_subscriptions`、`notification_logs` 五张表与 `inventory_flows.mixed_batch_id`；种子新增「其他 → 混装暂存」系统内置叶子品类
- **管理端真密码登录 API 与双通道门禁**：新增 `POST /api/admin/auth/login`（`ADMIN_PASSWORD` 未设则回退 `ADMIN_TOKEN`，校验 `SESSION_SECRET` 非空，签发 `sub="admin"` 会话 token，默认 12h TTL，同 IP 60 秒失败 10 次返 429）与 `POST /api/admin/auth/logout`；`require_admin` 同时接受原 `X-Admin-Token` 静态令牌（verify/旧客户端兼容）与密码登录会话 token（`X-Admin-Token` 或 `Authorization: Bearer`）；用户接口拒绝 `sub="admin"` 的 token
- **下单手机号与真实预约时段**：上门单强制 11 位手机号（`contact_phone` → 用户资料 `phone` → 地址串正则兜底，仍无则 422；首次填写自动回写 `users.phone`）；`slot_date` + 三档时段白名单（`09:00–12:00`/`14:00–17:00`/`18:00–20:00`），开始时间已过返 422「该时段已过」；兼容旧客户端白名单内 legacy 时段文案；所有新单生成 6 位 `verify_code`
- **订单查询与状态留痕**：`accept` 写 `accepted_at`、结算完成写 `done_at`、用户/站长取消写 `cancelled_at`；新增 `GET /api/admin/orders` 历史查询（状态、单号/电话/地址关键字、起止日期、分页下推 SQL）；`PUT /api/admin/orders/{id}/slot` 支持 `slot_date`+`time_slot` 改期并拒绝过去时段；`/api/orders/mine` 支持 `status`（含 `ongoing`）与分页并返回 `total`
- **抹零与赊账挂账地基**：结算支持 `discount_amount`（`0 <= discount <= gross`，实付 `amount = gross - discount`，台账 `amount` 实付语义不变）与 `remark`；`method="credit"` 赊账要求可定位手机号（散客自动建 `walkin` 订单存 `contact_name`/`contact_phone`），同事务写 `credit_records(kind="debit")` 欠款流水，依托结算幂等键同事务回滚防重；还款接口与界面留刀 5
- **价目与品类单位**：品类支持 `unit`（按重锁 `kg`，按件默认 `台` 可改）并同步今日 `PriceItem.unit`；品类/下单/价目输出不再写死「台」；`/api/prices/categories` 返回 `effective_date`（当前生效价目日期）并排除「混装暂存」；「混装暂存」受保护不可改删、不可普通下单
- **地址簿与用户资料**：地址支持 `contact_name`/`phone` 分字段并兼容旧 `contact` 自动拆分；新增 `GET/PUT /api/user/profile` 读取/修改本人昵称与手机号；微信登录 422/502 错误文案不再外泄上游 `errmsg` 原文

### 设计原理
- `settlements.amount` 保持实付语义，`gross_amount`/`discount_amount` 仅作议价抹零留痕，避免台账三账同源与既有查询口径漂移
- 管理端鉴权双通道而非一刀切替换：静态令牌保留给隔离验收脚本，密码会话供刀 4 真登录页使用；`sub="admin"` 与用户 `openid` 命名空间在 `get_current_user` 显式隔离
- 赊账欠款走纯流水 `credit_records`（`customer_key` 为 `u:<uid>` 或 `p:<phone>`），后续还款/查询以 SUM 聚合实时算余额，不与 `Settlement.amount` 重复记现金账

### 注意事项
- 本刀只动后端与迁移，未改 `admin/src` 或 `miniprogram/`：管理端密码登录页/退出守卫在刀 4 落地，当前管理端前端仍用构建期 `VITE_ADMIN_TOKEN`；赊账还款查询、混装收购拆包接口、80mm 小票/结算单图片与微信订阅消息发送在刀 5 落地（本刀已建齐表结构）
- 启用密码会话登录必须在 `.env` 配置 `SESSION_SECRET` 与强口令 `ADMIN_PASSWORD`；轮换 `SESSION_SECRET` 会同时使管理端与用户端全部 HMAC 会话立即失效
- 「混装暂存」为系统内置虚拟品类（不回填价目列表、不可改删），库存混装拆分出/入库守恒逻辑在刀 5 实现
- 验证证据（未运行任何 Codex/review.sh 复审）：全量 pytest **258 passed / 0 skipped**（`pytest-test-baseline.txt` 已更新为 258 项）；`bash scripts/verify-orders.sh` 连续 2 次 `ORDERS SLICE VERIFICATION PASSED`（含新增的密码登录换 token 调 `/board` 与 401 拒绝断言），运行前后开发库 `orders=1 / settlements=0 / sales=4 / inventory_flows=0` 0 变化、临时库零残留；`admin` `npm test` 与 `npm run build` 通过

## [0.21.0-data-isolation-brand] - 2026-12-21

### 功能
- **verify 与 pytest 彻底脱离开发库**：新增 `scripts/db/temp_db.py`，统一创建 `waste_recycling_verify_*` / `waste_recycling_pytest_*` 一次性数据库，执行 Alembic head 与种子后运行验收；结束先回收服务/连接，再按库名正则白名单强删，禁止误删开发库
- `verify-orders.sh` 在所有分段前导出临时 `DATABASE_URL`，动态端口 uvicorn、Alembic、种子、直连 SQL 与 pytest 子进程均只触临时库；站点唯一标记证明 HTTP 命中本轮实例；删除不再需要的 LLM 快照/恢复机制
- **物理备份后经用户确认清洗开发库**：独立恢复点 `C:\Work\backups\waste-recycling\manual-pre-clean-20261221\waste_recycling_before_test_residue_clean_20261221.dump`；dry-run 清单确认后，订单 293→1、结算 190→0、卖货 122→4、库存流水 207→0、用户 12→1。保留真实微信用户待接单与 4 条非测试卖货记录；脚本绑定固定 ID 清单与完整快照，不再按业务类型/关键词重新扩大删除范围
- **品牌统一「仓笑」**：后端站点默认值、新库种子与既有库前向迁移、小程序登录/导航/兜底站点与动态头像、管理端标题/侧栏/设置占位及全部相关测试断言同步；管理端侧栏读取站点单例名称并在设置保存后即时同步

### 设计原理
- 原有 verify 自起 8010 但未覆盖 `DATABASE_URL`，pytest 也硬编码开发库，提交型用例和种子会留下真实行；整体临时库比逐表快照恢复更彻底，也少一类中断恢复失败点
- `drop_temp_db` 只接受 `^waste_recycling_(verify|pytest)_[a-z0-9_]+$`，并在建库后核对 `current_database()`；业务删除采用默认 dry-run、独立物理备份、用户确认的固定 ID 清单、实例/快照/保留记录硬校验、锁表与单事务外键顺序

### 注意事项
- 本机无 D 盘，备份/恢复示例统一显式使用 `C:\Work\backups\waste-recycling`；一次性清洗脚本只允许本机 5432 的 `waste/waste_recycling` 且必须匹配本次已审批快照，不适用于其他部署或后续新数据
- 无业务表结构变更；新增数据迁移 `a1b2c3d4e5f6`，只把已知旧默认站点名升级为「仓笑」，保留自定义名称和其他站点/LLM 配置，downgrade 不反向改名以避免覆盖后来主动设置的品牌
- 最新验证：pytest 244 passed；vitest 8 文件 79 用例通过；`bash -a` 与普通完整 verify 连续两轮均 `tests=244, full-baseline=matched` 且 `ORDERS SLICE VERIFICATION PASSED`；双 PowerShell 36 组快照/保留故障及四项变异自检与双宿主正常 `-WhatIf` 退出码 0 回归、真实并发、边界负向对照、admin build、真实备份 `round19-final` `pg_restore --list` 均通过，开发库计数不变、临时库零残留。第十九轮 REJECT 修复与逐项裁决已完成（见 `.reviews/0.21.0-round19/lead-judgment.md`），第二十轮复审按用户决定不再追跑（第十九轮修复未经复审确认无 high/medium，风险如实记录）

### 第十五轮审查修复轮（codex ×3 REJECT：12 项去重全部落地）
- **正式轮换只在全成功后发布**：候选 dump 经 PGDMP 魔数 + 同目录 `pg_restore -f NUL` 全解码（拒绝冻结前已损坏档哈希）后，冻结长度/SHA-256 并移入 `<name>.dump.candidate` 非轮换暂存命名空间；primary、快照/本地进程清理和临时文件清理全过且暂存复核通过后才原子 Move 成正式 `.dump`；强杀/失败运行不污染正式 `Keep` 配额。
- **保留删除逐档容错与证据防覆盖**：历史旧档逐个 try/catch 删除，单档占用不再跳过新档终检；新档完整时旧档删除异常报 `retention_cleanup_failed` 但保留已验证新档作恢复点；仅新档自身删后复核失败才隔离为带唯一 GUID 且不带 `-Force` 的 `.dump.<guid>.quarantine`（绝不覆盖历史隔离证据）。
- **临时库删除跨实例防护、token 防泄漏与瞬态重试**：`drop_temp_db` 删除前核验管理连接与目标连接 `pg_control_system()` 实例/数字端点三元组一致且管理端身份不变；`_engine(hide_parameters=True)` 阻止所有权 INSERT 失败异常泄漏 token；非超级用户 `DROP ... FORCE` 遇超级用户后台进程短暂在场（`42501` 等瞬态 SQLSTATE）最多重试 5 次并在同一锁内完整重跑全部身份/所有权核验，非瞬态错误与守卫拒绝绝不重试。
- **平台白名单收窄与故障证据真实性**：`stop_pid` 白名单收窄为仅 `MINGW*`/`MSYS*`/`CYGWIN*`（`listener_state` 仅实现 Windows 内核监听表证明），`Linux`/`Darwin`/未知输出一律报 `platform_unrecognized` 拒绝；快照故障脚本改用 `run_injected` Popen 超时杀树收全输出、统一身份提取、后端兜底先于文件清理，修正 `rc==0` 假绿改写与中文控制台编码；SHA-256 同长度翻字节 + 变异自检（放行哈希比较后必须 `unexpectedly succeeded`）独立证明摘要检查生效；`.quarantine` 预置诱饵断言哈希不变；并发脚本只杀本轮 Popen 后代、连接参数/`-PgBinDir`/`PGPASSWORD` 与建库一致、`mkdtemp` 移入 `try` 内且前缀执行不增临时目录。
- **实证**：全量 pytest 244 passed，`bash -a` 与普通 verify 连续两轮 244 pytest `full-baseline=matched`、vitest 8 文件与小程序全检查 PASSED；双 PowerShell 14 场景 × 2 = 28 组故障全过（含新增 `pre-freeze-corrupt` 解码关闭变异红测、强杀暂存、删除占用、超时兜底）及 SHA-256 变异自检 PASS；真实并发、双 PowerShell 超时、admin build 与真实开发库备份 `pg_restore --list` 通过；开发库真实业务计数不变、临时库零残留、原始恢复点哈希不变。逐项裁决见 `.reviews/0.21.0-round15/lead-judgment.md`，第十六轮复审待运行。

### 第十六轮审查修复轮（codex ×3 REJECT：11 项去重全部落地）
- **正常 `-WhatIf` 预演真绿与可观测完成**：`$dryRun` 跳过发布/轮换但保留清理核验，正常 `-WhatIf` 双宿主 `rc=0` 且在快照/临时文件清理、暂存清理与锁释放全部核验通过后于外层 `finally` 末尾打印「WhatIf 预览完成」（修正早期 `return` 导致尾日志不可达问题，自动化回归抓出并闭环）。
- **解码-冻结不可变窗口**：`$hashStream` 以 `FileShare.Read` 拒绝写/删共享，贯穿 `pg_restore -f NUL` 前后两次长度与 SHA-256 比对，解码后窗口内任何篡改均拒绝进入轮换；快照服务端 `statement_timeout` 与 `idle_in_transaction_session_timeout` 提升至 1 小时以覆盖 `pg_dump` 900s + `pg_restore` 900s 与哈希余量；未发布 `.candidate` 清理前移到锁释放之前并汇总 `staging_cleanup_failed`。
- **故障 harness 证据真实性与安全回收**：去掉对已退出 `snapshot_pid` 的盲 `taskkill`，改为 CIM 名称+可执行路径+启动时间核验的单次 psql 回收；`run_injected` 兼容二次超时与 `taskkill` 异常不丢部分输出，仅在实际杀树成功时打 `TEST_TIMEOUT_KILLED=1`；隔离断言改为 `*.quarantine` 前后集合差匹配唯一 GUID 隔离档（诱饵不再满足）；`retention-delete-failure` 按 DESC 锁中间档，精确验证锁前后旧档处理、锁定档完整保留及本轮新增正式档唯一可解码；新增「不隔离直接删坏档」「删除遇错即中止循环」及 `run_injected`/`stop_related_processes` 负向对照测试。
- **并发归属与端点、提前平台预检**：并发第三次备份改 `Popen` 纳入 `processes` 归属，`stop_related_processes` 要求全部命令行含本临时库名的进程消失（非后代不杀也不 DROP）；`-DbHost/-Port/-Username` 改从临时库实时查询 `inet_server_addr()/inet_server_port()/current_user`；`verify-orders.sh` 在创建临时库前新增 `check_tree_capability` 预检（平台白名单 + `taskkill`/`powershell.exe` 可用性），未通过拒绝建库。
- **实证**：pytest 244 passed；`bash -a` 与普通 verify 两轮 244 `full-baseline=matched` + vitest 8 文件 + 小程序全检查 PASSED；双 PowerShell 15 场景 × 2 = 30 组故障、三项变异自检、双宿主正常 `-WhatIf` rc=0 回归单次端到端 RC=0；并发/边界/超时/观察端点/JUnit 28 项全过；admin build、真实开发库备份（`round16-final`，`pg_restore --list` 通过）与开发库零污染核对通过。逐项裁决见 `.reviews/0.21.0-round16/lead-judgment.md`，第十七轮复审待运行。

### 第十七轮审查修复轮（codex ×3 REJECT：10 项去重全部落地）
- **正式档全周期句柄保护与零恢复点防线**：发布后原子 Move 完成即打开 `$finalStream`（`FileShare.Read`）持有至终检，**在删除任何旧档之前**先从该句柄复核长度+SHA-256（不符报 `final_artifact_invalid_before_retention` 且不删旧档），保留循环后再从同一句柄终检，仅新档自身终检失败才先释放句柄再隔离为 `<safeDb前20字符>.dump.<guid>.quarantine`（缩短前缀避免 PS 5.1 `Move-Item` 超 260 字符 MAX_PATH 失败）；新场景 `post-publish-tamper-window` 先 RED（复现 Keep=1 旧档已删+篡改新档被隔离导致正式域 0 恢复点）后 GREEN（外部写入被 OS 句柄锁阻止、rc=0、新档完整保留），独立 `retention-postcheck-quarantine` 覆盖隔离分支并接入隔离变异自检。
- **psql 精确身份单次回收与故障子进程文件重定向**：`stop_owned_psql` 改为启动时冻结 `CreationDate.ToUniversalTime().Ticks` 精确相等 + 名称/路径核验，CIM 查询 `ErrorActionPreference='Stop'` 不把查询失败误判已退出，模块级集合保证同一 PID 最多回收一次、缺 ticks fail-closed；`run_injected` stdout/stderr 改临时文件重定向并从磁盘读回，杜绝 Windows 管道超时 `TimeoutExpired.output=None` 丢失身份输出绕过后端兜底，仅在确认杀树退出时打 `TEST_TIMEOUT_KILLED=1`（配 AST 单测、2 负向对照与真实 Windows 孙进程集成测试）。
- **故障断言收紧与预检补全**：`post-decode-tamper-window` 强制写入阻止/成功互斥且非超时，阻止分支必须 rc=0 且唯一正式档哈希等于未篡改值，成功分支必须指定双哈希错误且旧基准完整；`staged-kill-before-publish` 要求 `.Kill()` 前 `TEST_STAGED_BEFORE_KILL` 标记与 `.candidate` 实际存在且 `PGDMP` 有效；`check_tree_capability` 预检补 `ps -W` 与 GNU `timeout --kill-after` 实测及 `ps`/`timeout` 命令存在性检查。
- **故障测试隔离与资源收尾**：快照故障矩阵自身创建独立 `waste_recycling_verify_*` 临时库（`seed=False`）并从环境移除删库 token/OID，observer 与备份参数全部指向临时库实时数字端点，正常与异常退出均 `drop_temp_db`；每轮注入设独立 `TEMP`/`TMP` 目录并在退出后清理；并发脚本补 `process.kill()` 兜底、根进程 `poll() is None` 未清零前拒绝 DROP，`hold_schema_lock` 在 `finally` 关闭连接、`marker_engine` `finally` dispose。
- **实证**：pytest 244 passed；`bash -a` 与普通 verify 两轮 `full-baseline=matched` PASSED；双 PowerShell 16 场景 × 2 = 32 组故障 + 三项变异自检 + 双宿主正常 `-WhatIf` rc=0 回归单次端到端 RC=0，故障临时库已删除；并发/边界/超时/JUnit 28 项、admin build、真实备份 `round17-final`（43,315B，`pg_restore --list` 143 行）与开发库零污染/零临时库核对通过。逐项裁决见 `.reviews/0.21.0-round17/lead-judgment.md`，第十八轮复审待运行。

### 第十八轮审查修复轮（codex ×3 REJECT：9 项去重全部落地）
- **发布首检失败亦隔离坏档**：`Move-Item` 发布后到首次 `File.Open`+句柄长度/SHA-256 复核之间被篡改或不可读时，先释放句柄再用统一非覆盖 helper `Move-BackupToQuarantine`（`<safeDb前20字符>.dump.<guid>.quarantine`）隔离坏档并报 `final_artifact_invalid_before_retention`，坏档不再占用正式轮换 `Keep` 名额、绝不删旧档；新场景 `post-publish-pre-open-corrupt`（Keep=2）双宿主验证坏档 B 被隔离、基准 A 不动，随后正常第三轮 C 保留 `{A, C}`。
- **句柄绑定终止 psql 与真实 PID 复用防护**：`stop_owned_psql` 改为一次 `Process.GetProcessById` 持有句柄，在同一句柄上核对 `StartTime` Ticks 与 CIM 路径后调 `$proc.Kill()`（不再 `Stop-Process -Id` 二次解析 PID），去重键改 `(pid, ticks)`；实测遭遇原 psql 退出后 PID 立即被 `WeChatAppEx.exe` 复用，句柄 Ticks 检查成功拦截误杀；`tasklist` 断言改为过滤 `IMAGENAME eq psql.exe` 并核 CSV 行，避免把复用 PID 误判为 psql 存活；区分「PID 被无关进程复用（不阻塞 DROP）」与「本人进程杀不掉（记禁删原因）」。
- **未确认进程树禁 FORCE DROP 与清理时序**：新增 `_drop_forbidden_reasons`，超时杀树未确认或本人 psql 停止未确认即登记，`_drop_fault_db` 遇非空禁删原因直接拒绝 DROP 抛错；`BACKUP_SCENARIO` 校验前移到建库前，建库后立即注册 atexit 再查端点；`_fault_db_dropped` 仅在 `drop_temp_db` 成功后置 True；单场景与全量所有正常路径末尾均显式 `_drop_fault_db()` 验证删库成功后才退出 0。
- **测试真实性与安全断言收紧**：修复 `observer-endpoint.py` 因 `fault_base_url`/`fault_db_name` 改名未同步而 NameError 的问题并纳入必跑验证；6 个明确取消故障场景白名单外 `script_leftovers` 非空必须在测试兜底前判失败；`post-publish`/`post-decode` 注入只在写动作上捕获 `System.IO.IOException`（读/算异常直接失败）；`post-decode` blocked 分支要求正式档为全新路径、succeeded 分支核旧档 `previous_hash`；并发脚本删除所有权核验前的宽泛 `pg_cancel_backend`，改被动等待后端退出且未清零不 DROP。
- **进程树预检与实际回收一致**：`check_tree_capability` 与 `stop_pid` 统一 `timeout --kill-after=2s 10s`；预检实测 `ps -W -p "$$"` 并校验表头、单行、首列 PID 与第四列 WINPID，配 `awk` 工具检查；`stop_pid` 先查 `ps` 退出码再按首列精确匹配取 WINPID，配错 PID 行/多行/非零退出反例及不调用 `taskkill` 证明。
- **实证**：pytest 244 passed，`bash -a` 与普通 verify 两轮 `full-baseline=matched` PASSED；双 PowerShell 17 场景 × 2 = 34 组故障 + 三项变异自检 + 双宿主 `-WhatIf` 回归单次 RC=0 并显式删库；安全/边界单测、observer 端点、并发、JUnit 28 项、admin build 全过；真实备份 `round18-final`（43,315B，`pg_restore --list` 143 行）与开发库零变化/零临时库核对通过。逐项裁决见 `.reviews/0.21.0-round18/lead-judgment.md`，第十九轮复审待运行。

### 第十九轮审查修复轮（codex ×3 REJECT：9 项去重全部落地；第二十轮复审按用户决定不再追跑）
- **隔离失败持久标记跨轮保护**：首检/终检隔离 Move 被外部 `FileShare.None` 锁阻断时写入 `.quarantine-pending` 标记；后续轮次锁内先重试隔离，仍锁报 `quarantine_pending_still_locked` 拒绝淘汰历史保护旧档配额；删后终检读取异常并入同一隔离分支。新增 `post-publish-quarantine-still-locked`（18 场景 × 2 = 36 组）与第 4 项标记抑制变异自检。
- **psql 内核句柄与默认禁删**：`stop_owned_psql` 改 `OpenProcess` 显式句柄 + `GetProcessTimes`（与冻结 `StartTime` 同源）+ `QueryFullProcessImageNameW` + `TerminateProcess` + `CloseHandle`；`psql:` 禁删键在调用前写入，仅白名单回执解除，空输出/超时/非零退出均阻 DROP。
- **全部备份子进程统一 Job 生命周期**：`run_injected` 改 `temp_db` Job Object + 启动闸 + `run:` 默认禁删键（Job 空证明、close、输出读回全成才解除），baseline/跨轮/WhatIf 全部走 `run_backup`；pytest 去掉裸 PID `taskkill` 兜底。
- **临时库创建实例绑定与临界区后端检查**：`_temp_db_ownership` 新增 `instance_key`（建库连接冻结 `system_identifier|addr|port`）并在 `drop_temp_db` 临界区比对；新增 `_require_no_other_backends` 并在 `backup-concurrency.py` 启用。
- **测试假绿根除与预检补强**：`pre-freeze-corrupt` 改破坏 `PGDMP` 首字节魔数确保确定性拒绝；`retention-delete-failure` 时间戳替换锚定结尾；基线场景强制 `previous_recovery` 非空断言；`stop_pid` 补 `WINPID` 表头与正整数校验，负向测试改磁盘计数哨兵并附变异反例。实证：244 pytest、两轮 verify、36 组故障+四项变异+双宿主 WhatIf RC=0、vitest 79、真实备份 `round19-final` 全过（`.reviews/0.21.0-round19/lead-judgment.md`）。

### 第一轮审查修复轮（codex ×3：REJECT → 全部安全共识落地）
- **清洗安全**：修正标准入口路径；从独立备份提取并冻结本次用户确认的逐表 ID，apply 锁表后核对全表总数、目标 ID、保留订单/卖货及站点旧值，任何新增或漂移均拒绝；移除 walkin/关键词动态删除与站点/LLM 全量重置
- **目标身份**：清洗限制本机 loopback + 5432 + 开发角色/库名并叠加完整快照；pytest 在导入后立即核验实际 engine/current_database；verify 主服务与可选实弹服务改动态端口 + 唯一站点标记
- **资源与凭据**：临时库仅清理本轮 CREATE 成功的资源，覆盖 `BaseException`；drop 从继承环境读 URL，uvicorn 不再把 URL 放进命令行；create 输出无换行 URL；curl 和进程回收有界，PASSED 仅在成功删库后打印
- **品牌与重复工作**：独立归档清洗前恢复点；新增前向品牌迁移；侧栏保存事件同步并加测试；删除重复迁移/seed/登录测试，pytest 正常删库后注销 atexit
- **Lead Judgment**：接受全部实质安全问题；驳回「侧栏固定写死仓笑、删除动态站点状态」建议，因为站点名是正式可编辑字段。Skeptic 所述小程序 `config.js` 未改属于审查排除文件造成的证据缺口，实际品牌与测试均已更新。完整裁决见 `.reviews/0.21.0-round1/lead-judgment.md`

### 第二轮审查修复轮（codex ×3：REJECT → 内容/实例/所有权三层绑定）
- **清洗内容冻结**：9 张相关表按 ID 排序的 `row_to_json` 全字段 SHA-256 纳入清单；原地修改、保留订单明细变化、新增/删除均拒绝。拒绝全部 URL 查询参数，连接后核对 PostgreSQL `system_identifier`、实际 server addr/port/user/db；独立备份同时校验大小、SHA-256 与 PGDMP 魔数
- **临时库所有权**：建库写入随机所有权 token，正常删除前重新读取 token 和 OID，verify 使用 readonly 冻结 URL；新增错误 token 拒绝且数据库仍可用回归。建库/迁移/种子/连接均加超时并回收超时子进程
- **验收不可绕过**：入口 unset `PYTHONOPTIMIZE`，站点标记改显式条件，端口输出无换行；xtrace 全程关闭；进程终止失败不再删库或打印 PASSED；删除固定 pg_isready 第二套连接配置和实弹末尾无消费者的品牌恢复
- **前端与迁移**：App 初始 GET 加版本闸，旧响应不得覆盖保存事件并新增集成测试；历史迁移恢复旧默认值，由前向迁移独立证明品牌升级；头像按 Unicode 码点取首字；清洗成功日志移到实际提交后
- **实证**：在备份还原库模拟同 ID 改 memo/amount，摘要拒绝生效；正确快照精准清洗通过。`PYTHONOPTIMIZE=1 bash -x` 整轮验收通过且日志无数据库 URL；带 `connect_timeout` 查询参数的临时库建删通过

### 第三轮审查修复轮（codex ×3：REJECT → 所有权/真实执行/保留对象补证）
- **创建身份闭环**：CREATE 后立即冻结数据库 OID，库内所有权表同时保存 token/OID；正常与初始化异常清理统一校验创建 OID、实际 OID、库内 OID 和 token，同名建删使用 advisory lock，无法证明身份时保留数据库；所有权行写入前的早期失败也仅在建库异常路径凭创建 OID 清理，正常删除遇所有权表缺失仍拒绝。迁移/种子子进程改临时文件输出 + Windows 进程树回收 + 有界 wait，杜绝后代继承管道造成无界 EOF 等待；uvicorn 显式单 worker
- **全量验收不可被环境缩减**：入口同时清除 `PYTHONOPTIMIZE` 与 `PYTEST_ADDOPTS`，pytest 通过 JUnit 核对 tests≥220 且 skipped=0；站点标记前核验迁移后原始品牌，身份确认后补 `/health`，实弹段同样固定单 worker 与健康检查
- **保留对象逐项回读**：清洗清单新增真实用户与真实明细，执行前检查所有保留 ID 与删除集合互斥，提交前逐字段核对真实用户、订单、明细和 4 条卖货；新增保留 ID 冲突单测。每日备份按 `主机_端口` 子目录隔离保留配额，既有根目录归档不移动、不清理
- **实证**：新增错误 OID、初始化失败安全清理、两种旧默认品牌/自定义品牌迁移回归，总计 226 passed；外部注入 `PYTEST_ADDOPTS=--collect-only PYTHONOPTIMIZE=1 bash -x` 仍实际执行 226 例并 PASSED，日志无连接串；备份还原库中精准清洗与保留行断言通过。第四轮复核结果另记 Lead Judgment

### 第四轮审查修复轮（codex ×3：REJECT → 迁移目标/隐私/真实进程树补证）
- **迁移目标固定**：公共 `_run` 同时设置 `ALEMBIC_CONFIG=server/alembic.ini` 与命令行 `-c`，品牌迁移测试复用同一临时文件输出、有界 wait 和 Windows 进程树执行器；外部伪造配置不能再带偏迁移目标
- **清单脱敏与完整保留核验**：删除真实 OpenID、订单号、交易金额和备注原文，只保留内部行 ID 与 `row_to_json` SHA-256；提交前对真实用户、订单、明细和 4 条卖货重新计算全行摘要
- **所有权豁免收窄**：所有权事务提交后立即永久关闭 `_allow_uninitialized`，新增迁移删除所有权表后的拒删保留现场回归；JUnit 从 `tests>=220` 提升为精确 227 例、skipped=0 且关键安全测试必须出现
- **服务与备份真实身份**：uvicorn 显式 `UVICORN_RELOAD=0 WEB_CONCURRENCY=1 --workers 1`，Windows 用 `ps -W` 把 MSYS PID 映射为 WINPID 后回收进程树，删库前复查主/实弹 `/health`；备份清除连接目标继承覆盖，以实际 `system_identifier` 建 `pg_<实例ID>` 目录，并给文件名附加原始库名 SHA-256 摘要
- **实证**：定向安全测试 10 passed；在伪造 `ALEMBIC_CONFIG`、`UVICORN_RELOAD=true`、`WEB_CONCURRENCY=4`、`PYTEST_ADDOPTS=--collect-only`、`PYTHONOPTIMIZE=1` 与 `bash -x` 下同跑完整验收，227 例真实执行、PASSED、日志无连接串，开发库四表 `(1,0,4,0)` 不变且无临时库。首次清理实测发现 Git Bash PID 不能直接传给 `taskkill`，硬门按设计拒绝删库；修正 WINPID 映射后复跑通过。脱敏清单在独立备份还原库精准清洗通过，保留行全摘要、计数与站点字段一致，还原库已删除。hostile `PGHOSTADDR`/`PGSERVICEFILE` 下真实备份成功写入 `pg_7532417587154641800`，PGDMP 校验与环境恢复通过

### 第五轮审查修复轮（codex ×3：REJECT → 删除临界区/快照绑定/端口事实核验）
- **所有权竞态闭环**：`drop_temp_db` 先持管理库 advisory lock，再对目标 `_temp_db_ownership` 取 `ACCESS EXCLUSIVE` 锁并保持目标连接到 `DROP ... FORCE`，任何非协作写入也无法穿过复核后的窗口；新增“等待锁时删除所有权表”并发回归，原测试的手工强删改为恢复原所有权行后走公共删除入口
- **备份与导出绑定同一实例**：`psql -X` 禁止启动配置，保持只读 `REPEATABLE READ` 事务并导出 snapshot，`pg_dump --snapshot` 跨实例导入必然失败；身份/snapshot 严格唯一行校验，支持十六进制 snapshot ID。PowerShell 5.1 通过局部 `$WhatIfPreference` 隔离兼容只读会话，外层 WhatIf 仍禁止备份与删除
- **验收环境边界**：入口清空继承 `LIVE_BASE`；健康探针改直连 HTTP + Windows 监听表，HTTP 500 或无响应监听都判存活，仅无监听允许删库。JUnit 精确 228 例并覆盖全部 8 个临时库安全测试、清洗/品牌关键测试，拒绝重复测试标识；CHANGELOG 残留真实订单号同步删除
- **实证**：定向安全测试 11 passed；完整污染环境 verify 在额外注入健康外部 `LIVE_BASE` 时仍 228 passed、PASSED，开发库不变且临时库 `[]`。HTTP 500/无监听探针实测通过。伪造 `PSQLRC` + 无效连接环境下，PowerShell 7 与 5.1 均生成快照绑定 PGDMP 备份，5.1 WhatIf/真实执行、环境恢复与零快照会话残留通过；调试发现 snapshot 段为十六进制后已修正并复测

### 第六轮审查修复轮（codex ×3：REJECT → 快照后端/并发保留/失败回执闭环）
- **快照事务显式回收**：持有者使用唯一 `application_name` 与 15 分钟服务端超时，结束后通过第二连接 `pg_cancel_backend` 取消 `pg_sleep`、执行 ROLLBACK，并轮询 `pg_stat_activity` 确认后端消失；只有本地客户端退出不再算清理成功，核验失败整个备份任务失败
- **并发保留串行化**：同一备份根+`-DeploymentId`+数据库以 `FileShare.None` 独占锁覆盖快照、导出、发布与保留清理；目录增加部署标识和摘要，避免物理克隆共享 `system_identifier` 时互相淘汰恢复点
- **验收失败语义收紧**：无监听只认 PowerShell 正常执行后的显式 `CLOSED` 回执和专用码 10，PowerShell/Python 异常均拒绝删库；ConnectionRefused 也复核监听表。两次 `taskkill` 增加 10 秒硬超时，全部本机 curl 使用 `-q --noproxy '*'`；成功删除动态服务日志，失败保留路径
- **测试证据完整化**：新增完整 230 个 pytest 标识基线，JUnit 比较缺失/意外/重复而非只比数量；品牌迁移固定 `e6f7a8b9c0d1 ↔ a1b2c3d4e5f6` 往返。测试异常清理不再 `TRUNCATE` 未知所有权，新增同 OID 不同 token 拒改拒删、所有权核验后写入阻塞至 FORCE 两项真实并发回归；删除未消费的 `clean_site` 清单块
- **实证**：定向安全测试 12 passed，完整污染验收在恶意 `.curlrc`、不可达代理、错误迁移配置/测试参数及健康外部 `LIVE_BASE` 下仍 230 passed、完整基线匹配、79 vitest 与小程序全检查通过；替换一个非关键测试的 JUnit 故障注入被缺失/意外集合拒绝。PowerShell 7/5.1 WhatIf 与真实备份均确认快照后端退出；跨版本并发 `Keep=1` 测试在首轮快照后创建标记表，最终唯一归档包含该标记，证明保留较新快照。探针实测无监听=10、静默监听=存活、HTTP 500=存活，PowerShell 失败=未知；开发库 `(1,0,4,0)` 不变，临时库和快照后端均为 0

### 第七轮审查修复轮（codex ×3：REJECT → 冻结实例/有界进程/进程树实证）
- **送审与并发边界**：完整 pytest 基线以 intent-to-add 纳入审查 diff；备份锁键删除路径哈希，只保留部署+数据库身份，真实路径与 junction 指向同一物理锁文件
- **备份身份与清理闭环**：首轮快照同时冻结 `system_identifier`、backend PID、数字 server addr/port；导出与控制连接使用冻结端点，取消要求 `$systemIdentifier|t`，消失核验要求 `$systemIdentifier|0`。`pg_dump` 900 秒、控制 psql 20 秒进程级总期限，超时强制回收；服务端取消失败不再跳过本地 psql 回收，server/local 错误分别报告。进程执行器使用 .NET 异步 stdout/stderr 排水，兼容 PowerShell 5.1，启动失败不被清理异常覆盖
- **验收与临时库进程安全**：HTTP 探针收到任意有效响应头立即判存活，不读取正文；慢正文与断正文故障注入均快速返回。`taskkill` 检查返回码并遍历 Windows 进程表验证后代退出，失败抛 `ProcessTreeCleanupError` 且建库异常路径禁止继续 DROP；修复死根 PID 被误报存活并保留回归
- **测试门禁去重**：所有权锁测试必须观察到 PostgreSQL `wait_event_type='Lock'` 才放行 FORCE；完整基线之外重复的 13 个关键测试硬编码清单删除，JUnit 以 `Counter` 检查重复。新增两项进程安全测试后重建 232 行完整基线
- **实证**：PowerShell 7/5.1 WhatIf、真实 PGDMP 备份、进程总超时及启动失败诊断全部通过；注入 `pg_cancel_backend` 失败后两版本本地 psql 均确认退出。真实路径+junction 的跨版本并发 `Keep=1` 最终仅生成本轮唯一归档且包含首轮快照后的标记表。232 passed、79 vitest、小程序全检查通过，恶意环境污染下完整 verify 连续两次 PASSED；开发库 `(1,1,0,4,0,1,0)` 不变，临时库与备份后端均为 0。调试中还发现并修复探针误写为不存在的 `HTTPConnection.getstatus()`，由慢/断正文红测复验

### 第八轮审查修复轮（codex ×3：REJECT → Job 生命周期/严格回执/证据链闭环）
- **Windows 进程生命周期改由 Job Object 约束**：删除事后 CIM 父子关系遍历与 `taskkill` 授权依据，迁移根进程立即纳入 kill-on-close Job；根进程正常、非零、超时和异常路径统一查询 Job 活动 PID 并回收全部后代，Job 状态无法证明为空时禁止 DROP。真实根→子→孙测试覆盖根退出码 0/2；品牌迁移遇 `ProcessTreeCleanupError` 同样保留数据库，安全测试只使用创建阶段独立冻结的 token/OID
- **备份等待与错误边界**：外部进程 stdout/stderr 改临时文件 + 共享读取，后代继承输出句柄不再造成无界 EOF；提前打开进程 Handle 兼容 PowerShell 5.1，强杀后布尔等待结果和启动路径诊断均纳入错误。取消 SQL 内绑定 system identifier/PID/application_name，空或错实例回执失败；primary/server/local 错误分开保留并统一报告
- **探针与 JUnit 硬门**：整个 HTTP 探针增加 8 秒墙钟，慢状态行/响应头滴流返回未知并拒绝 DROP；JUnit 只允许一个 testsuite，直接检查 failures/errors 和 testcase failure/error/skipped 子节点，失败时保留 XML 与服务日志
- **实证**：双 PowerShell 完成继承输出句柄后代、空/错实例取消、主备份+清理双失败等八组故障注入；无故障 WhatIf、真实 PGDMP 与真实路径+junction `Keep=1` 并发通过。完整基线按最新 JUnit 重建为 234 个唯一标识；234 passed、79 vitest、小程序全检查通过，污染环境 verify 连续两次 PASSED，开发库 `(1,1,0,4,0,1,0)` 不变且临时库/快照后端为 0。逐项裁决见 `.reviews/0.21.0-round8/lead-judgment.md`，第九轮复审待运行

### 第九轮审查修复轮（codex ×3：REJECT → 启动闸/删除边界/证据归属闭环）
- **Job 绑定前不再执行业务命令**：延迟绑定回归先稳定复现后代逃逸；受信任启动闸在父进程完成 Job 分配前只等待门文件。实测发现 venv `python.exe` 会先二次启动 base Python，导致 `Popen.pid` 与门内 PID 不同，闸改由 `_base_executable` 启动后，延迟绑定及根 0/2 退出的子/孙回收均通过。所有权 INSERT 成功后、事务提交前即永久关闭无令牌清理豁免，提交响应未知也保留数据库；纯进程测试改用无实际授权的占位 URL，修改 token 的异常测试只在单行仍匹配本测试值时恢复原 token
- **备份输出与恢复点边界**：外部进程诊断按初始文件长度且每路最多读取 1 MiB；持续输出后代和临时文件删除失败均明确报错，不再静默残留。消失核验仅允许原实例 `|1` 等待、`|0` 成功，错实例第一次出现即失败。`Keep=1` 强制保留本轮 `$finalPath`，历史仅保留 `Keep-1`，成功前复核新档 PGDMP；未来时间戳旧档实测不能淘汰新恢复点
- **验收结构与证据归属**：JUnit 全树只允许一个 testsuite，统计属性必须完整合法，testcase 必须直接属于该套件；嵌套失败套件和缺失属性均拒绝。主/实弹日志改 `mktemp`，同 PID 后续运行不能覆盖失败证据。故障脚本只处理本轮唯一 application_name+服务端 PID，先记录脚本自身残留再显式测试兜底；并发测试必须看到 B 的实际锁冲突后才创建后写标记，异常清理证明相关进程及临时库后端退出后才 DROP
- **权限边界不伪称消除**：PostgreSQL 不支持按 OID DROP，最终 OID 查询与按名 DROP 之间无法抵御同权限非协作管理员 FORCE 替换；文档明确管理连接/角色由脚本独占、禁止外部并发 DDL，同角色本就能直接删开发库，不伪造额外安全承诺
- **实证**：定向临时库/品牌测试 17 passed；完整 pytest 236 passed、79 vitest、admin build、小程序全检查及污染环境 verify 连续两次通过。双 PowerShell 输出上限/持续写入/残留报告与 10 组快照故障注入通过；真实路径+junction 锁竞争、后写标记归档和未来时间戳 `Keep=1` 通过；双 WhatIf 与真实开发库 PGDMP 备份通过，开发库七表不变、临时库/备份后端为零，独立清洗前恢复点哈希不变。逐项裁决见 `.reviews/0.21.0-round9/lead-judgment.md`，第十轮复审待运行

### 第十轮审查修复轮（codex ×3：REJECT → 提交/进程安全状态与证据实例闭环）
- **进程与提交许可独立成状态**：受信任启动闸仅自身使用 base Python `-I -S`，业务命令仍按原环境运行；真实延迟绑定 + `sitecustomize` 抢跑回归证明初始化钩子不能在 Job 分配前执行。`_run()` 移除子进程 `TEMP_DB_*` 删除授权，最终 Job 空证明与 close 成功才允许后续清理，目录异常或 `KeyboardInterrupt` 不能掩盖未证明状态。所有权 INSERT 后若提交结果未知，即使所有权行真实完整也禁止 DROP；新增实际提交成功、仅客户端结果未知且 DROP 零调用回归
- **快照与 JUnit 全路径一致**：通用执行器和快照身份轮询/诊断共用初始长度 + 1 MiB 有界读取；所有临时文件创建即登记，快照与失败 dump 删除失败汇总路径并使任务失败。JUnit 全树拒绝任意 failure/error/skipped，根 testsuites 汇总如存在必须完整且与唯一套件一致，新增嵌套、孤立和根统计反例
- **故障证据不再把未知当成功**：并发进程查询要求 CIM 成功回执与计数一致，taskkill/wait 失败阻止 DROP；后端观察连接使用被测备份实际报告的实例标识和数字端点，每次查询先核对 system identifier，兜底取消后继续确认消失。延迟绑定红测的 PID 兜底移入 finally，避免回归失败时遗留逃逸进程
- **实证**：新增核心红测修复前 6 项按预期失败，修复后临时库/品牌定向 19 passed；完整 pytest 238 passed、79 vitest、admin build、小程序全检查及污染环境 verify 连续两次通过。双 PowerShell 输出/清理故障与 12 组快照场景通过，快照文件占用明确报 `snapshot_temp_file_delete_failed`；真实并发锁竞争、后写标记和未来时间戳 Keep=1 通过；双 PowerShell WhatIf 与真实开发库 PGDMP 备份/恢复列举通过，开发库七表不变、临时库/备份后端为零，独立清洗前恢复点哈希不变。逐项裁决见 `.reviews/0.21.0-round10/lead-judgment.md`，第十一轮复审待运行

### 第十一轮审查修复轮（codex ×3：REJECT → 证据授权/命名空间/端点闭环）
- **测试清理不再反向授权**：提交未知回归在所有权 INSERT 时独立冻结 token/OID，当前行仅作比较，正常和异常清理都只使用创建身份。verify 入口清除调用方导出属性，删除授权保持 Shell 私有 readonly，不再被 uvicorn/npm/Node/pytest 等后代继承；仅最终 drop 通过 `env` 单进程注入，避免 readonly 临时赋值失败
- **畸形证据不得假绿**：JUnit 直接拒绝不支持的 XML 命名空间，新增命名空间 failure/error/skipped、suite/testcase 反例；CIM 回执严格校验首行计数、唯一正整数 PID 和 uint32 上限，非法/重复值不再被过滤为空集
- **观察与取消绑定冻结实例端点**：观察 URL 清除 `hostaddr/host/port/service/dbname` 查询覆盖，观察及兜底取消逐连接核对 system identifier、纯数字地址和端口；真实证据以 `host(inet_server_addr())` 统一 IPv6 `::1` 表示，避免 `::1/128` 误报。Windows `_run()` 只在进入 `Popen()` 前切换进程树未证明状态，启动前文件错误不再误导保留数据库
- **实证**：新增红测复现命名空间假绿、非法 PID 放行、授权泄漏、端点覆盖和启动前误报，修复后临时库/品牌定向 20 passed；完整 pytest 239 passed、79 vitest、admin build、小程序全检查及完整 verify 连续两次通过。JUnit 26 项故障/证据检查、双 PowerShell 12 组快照故障、输出超时和真实并发均通过；真实开发库 PGDMP 备份/恢复列举通过，开发库七表不变、临时库/备份后端为零，独立恢复点哈希不变。逐项裁决见 `.reviews/0.21.0-round11/lead-judgment.md`，第十二轮复审待运行

### 第十二轮审查修复轮（codex ×3：REJECT → argv/allexport/恢复点与可审证据闭环）
- **授权不进入无关环境或 argv**：verify 在首个外部程序前 `set +a` 并清除继承授权，回执冻结时显式 `export -n`；最终 drop 在子 Shell 内置 export 后直接 exec Python，不再经外部 `env` 传递密码/token。提交未知测试同时要求真实 COMMIT 确认和 INSERT 冻结身份才允许兜底，进程树故障测试也改为 INSERT 捕获 OID，不再回读授权
- **服务、JUnit 与备份边界补全**：uvicorn 根 PID 已退出不再假证后代退出；JUnit 拒绝元素及属性命名空间；备份数据库参数仅接受普通库名，取消/消失 SQL 同时核对实际数字地址端口。历史恢复点淘汰移到全部快照/临时文件清理成功之后并继续持锁，任何失败均不删除旧恢复点
- **故障证据可复审**：JUnit、CIM/凭据、观察端点、备份并发/清理/超时、服务与保留边界共 7 个脚本迁入 `scripts/verify/faults/` 并纳入 diff；修正迁移后的内部路径。新增真实 `Keep=1` 取消失败场景，双 PowerShell 均证明旧恢复点保留
- **实证**：`bash -a` 与普通完整 verify 连续两轮均为 239 pytest、79 vitest、小程序全检查和 PASSED；JUnit 27 项检查、双 PowerShell 原有 12 组及新增 2 组快照故障、真实并发和超时证据通过。真实开发库 PGDMP 备份/恢复列举通过，开发库七表不变、临时库/备份后端为零。逐项裁决见 `.reviews/0.21.0-round12/lead-judgment.md`，第十三轮复审待运行

### 第十三轮审查修复轮（codex ×3：REJECT → 恢复点/选项注入/进程降级与证据真实性闭环）
- **恢复点与导出目标**：新归档 PGDMP 复核移到首次历史删除之前，发布后截断时不得先淘汰基准恢复点；数据库名禁止前导连字符，`pg_dump` 改显式 `--dbname=<值>`，连接串和 `-s` 均在入口拒绝
- **进程与授权边界**：Windows 由 `uname` 判定，缺少 taskkill 或平台未知直接失败，不再退回普通 kill；并发脚本与 pytest conftest 冻结身份后立即移除三项删除授权，新增普通子进程零继承回归。最终 drop 的真实 argv、create 阶段环境与首个外部程序前防护顺序均纳入证据
- **故障证据自身可信**：observer 使用非空后端并验证正确身份取消一次、错误端点零取消；旧档保留测试改为本轮真实基准 + 同保留域 + SHA-256；双 PowerShell descendant/PID 文件进入 GUID 目录；JUnit retention 使用调用者 sentinel 防误删；六个 Python 故障入口拒绝优化模式，必要同步等待移出 assert
- **实证**：完整 pytest 240 passed，`bash -a` 与普通 verify 连续两轮均 240 pytest、79 vitest、小程序全检查和 PASSED；双 PowerShell 16 组快照/保留故障、真实并发与超时证据通过。admin build、真实开发库 PGDMP 备份/恢复列举、开发库七表不变、临时库/备份后端为零及独立恢复点哈希均通过。逐项裁决见 `.reviews/0.21.0-round13/lead-judgment.md`，第十四轮复审待运行

### 第十四轮审查修复轮（codex ×3：REJECT → 字节级恢复点复核/隔离命名空间与故障证据边界闭环）
- **新档完整性与轮换隔离**：发布前冻结候选档完整长度与 SHA-256，`Test-VerifiedDumpArtifact` 在首次历史删除前和删除完成后（持锁返回成功前）双重核对魔数+长度+SHA-256；任何失败或复核未通过的新档改名 `.dump.quarantine` 隔离（保留在盘、不占 `Keep` 配额、不被脚本删除）。部分截断（仅 64 字节 `PGDMP` 头）旧实现误报成功，修复后隔离且 `Keep=2` 第三轮仍同时保留基准 A 与新档 C；删后复核失败报 `final_artifact_invalid_after_retention`（`OPERATIONS.md` 明示不回滚已执行的历史删除）
- **平台白名单与授权早清**：`stop_pid` 仅允许 `MINGW*/MSYS*/CYGWIN*`（Windows 树）和 `Linux/Darwin`（POSIX），空串/未知输出/`uname` 非零均以 `platform_unrecognized` 拒绝普通 kill；并发故障脚本在首个外部 `mklink` 前清除调用者 `TEMP_DB_*`
- **故障脚本自包含与证据完整**：六个脚本仓库根统一 `Path(__file__).resolve().parents[3]`（PG bin 可用 `PG_BIN_DIR` 覆盖）；并发/快照注入文件按 PID+UUID 或独占临时目录隔离且只清本轮资源；快照故障先提取身份并建 observer 再断言，`BACKUP_SCENARIO` 白名单校验与 `executed_runs == expected_runs`（20=20）保证零执行不假绿；JUnit sentinel 直接执行入口真实初始化块并附删初始化负向自检
- **实证**：全量 pytest 240 passed；`bash -a` 与普通 verify 连续两轮 240 pytest、79 vitest、小程序全检查和 PASSED；双 PowerShell 20 组快照/保留故障、带调用者伪造 `TEMP_DB_*` 的真实并发、双 PowerShell 超时/输出截断、admin build、真实开发库备份 `pg_restore --list` 均通过。开发库标签化业务计数不变（订单 1 全属真实 openid 用户，测试用户 0）、临时库/备份后端为零、原始恢复点哈希不变。逐项裁决见 `.reviews/0.21.0-round14/lead-judgment.md`，第十五轮复审待运行

## [0.20.0-db-indexes] - 2026-12-14

### 功能
- **7 个非冗余热查询索引**（模型 `entities.py` + 手写迁移 `e6f7a8b9c0d1_hot_query_indexes.py`）：全库原 0 个二级索引（PG 不自动给外键建索引），新增 `settlements(created_at,id)`、`settlements(order_id,id)`、`sales(created_at,id)`、`inventory_flows(category_id,direction,created_at,id)`、`order_items(order_id)`、`orders(status,created_at,id)`、`orders(user_id,created_at,id)`
- **隔离基准脚本 `scripts/db/bench-indexes.py`**：创建一次性临时库 `waste_recycling_bench_<pid>` → 迁移至前版 `d5e6f7a8b9c0` → 集合式灌入 29 万行合成数据（30k 订单 / 40k 结算 / 40k 卖货 / 120k 流水）→ `ANALYZE` + 预热后实测 16 条热查询 `EXPLAIN (ANALYZE, BUFFERS)` → 迁移至 `head` 复测，`finally` 自动 `DROP DATABASE ... WITH (FORCE)`，产物落 gitignored `.reviews/index-bench/<ts>/`
- **新增 `server/tests/test_indexes.py`（5 例）**：模型索引精确匹配、无冗余单列索引、开发库 `inspect` 落库校验、事务内 `EXPLAIN` 验证品类+方向倒序命中复合索引且无顶层 `Sort`、迁移 `INDEXES` 与模型对称防漂移

### 设计原理
- **复合索引左前缀复用**：`inventory_flows(category_id, direction, created_at, id)` 同时覆盖品类+方向筛选与仅品类筛选（避免再建冗余单列 `category_id` 索引）；普通升序 btree 借助 PG 反向扫描直接满足 `ORDER BY created_at DESC, id DESC`，消除 Top-N 分页的全表 `Sort`
- **不写死全表聚合计划**：全表净结余/全量引用计数在 PG 下仍可能选 `Seq Scan + HashAggregate`（顺序读比随机回表便宜），只优化选择性查询、日期范围与 Top-N 排序

### 实测对比（临时库 PostgreSQL 16.9 热缓存，品类 12 含 7,500 条流水/2,500 条出库，用户 1 含 300 单，shared_buffers=128MB）
| 查询 | Before | After | 缓冲区 (hit) | 计划变化 |
|---|---:|---:|---|---|
| 台账全量 Top-20（`ledger_union_page_all`） | 57.87 ms | **0.04 ms** | 806 → 8 | Seq Scan×2 → Index Scan×2 |
| 库存品类+方向分页（`inventory_flows_cat_dir_page`） | 7.09 ms | **0.06 ms** | 1328 → 23 | Seq Scan → Index Scan（反向扫描免 Sort） |
| 居民我的订单（`my_orders`） | 1.93 ms | **0.03 ms** | 440 → 22 | Seq Scan → Index Only Scan |
| 订单明细水化（`order_items_hydrate`） | 4.51 ms | **0.06 ms** | 500 → 80 | Seq Scan → Index Scan |
| 按单查最新结算（`latest_settlement_by_order`） | 0.85 ms | **0.01 ms** | 124 → 3 | pkey 扫描 → Index Scan |
| 今日结算摘要（`settlements_today_summary`） | 2.32 ms | **0.08 ms** | 311 → 27 | Seq Scan → Bitmap Heap Scan |
| 台账 30 天 Top-20（`ledger_union_page_30d`） | 5.12 ms | **1.20 ms** | 704 → 61 | Seq Scan×2 → Bitmap Heap Scan×2 |
| 仅品类分页 / 卖货前结余校验 | 7.45 / 7.00 ms | 2.75 / 2.65 ms | 1328 → 1368 | 跨 direction 分组合并，Bitmap Heap Scan |
| 未筛选库存首页分页（`inventory_flows_unfiltered_page`） | 44.87 ms | 42.26 ms | 1371 → 1371 | 无全局 created_at 索引，仍为 Seq Scan（已知边界） |
| 全表净结余聚合（`inventory_net_balance`） | 66.94 ms | 65.94 ms | 1347 → 1347 | 仍为 Seq Scan（优化器正常决策） |

### 注意事项
- 零业务 SQL 变更、零新依赖、无 UI 改动（U0）；普通 `CREATE INDEX` 对每张表取 `SHARE` 锁（不阻塞读、阻塞写），普通 `DROP INDEX` 取 `ACCESS EXCLUSIVE` 锁（阻塞读写），均持有至整批迁移事务提交；迁移内置 `SET LOCAL lock_timeout = '15s'`，遇长事务持锁超过 15s 自动整批回滚释放锁，请在低峰维护窗口执行
- **禁止直接跑 `alembic revision --autogenerate`**：模型与库存在既有漂移（`SiteSettings` 模型未声明 `ck_site_settings_llm_provider`、`idempotency_key` 模型无长度而库为 `String(64)`），索引变更须手写迁移并做 `downgrade -1` / `upgrade head` 往返
- pytest 212 → 217；原始 JSON 计划归档于 `.reviews/index-bench/20261214-152948-13428/`

### 审查修复轮（两轮 codex ×3 三镜对抗审查：2 组 High / 多组 Medium/Low 落地，2 项部分驳回）
- **[High·三镜共识] 基准可能写入开发库**：`URL.set(database=...)` 保留连接串中的 `?dbname=` 查询参数可能覆盖临时库名；现剥离 `dbname` 参数并在建引擎后断言 `current_database() == bench_db` 才执行迁移/灌数（已做注入攻击实测，开发库行数不变）
- **[High·三镜共识] 库存三条基准测了不存在的品类 10（空索引查找）**：种子实际生成品类 11–26；改用含 7,500 条流水的品类 12，并在计时前用显式异常核对各窗口行数（含单独核对卖货 1,500 行、14 个日期桶、300 单用户、4 笔结算订单）与分页返回行数，全部重测更新上表
- **[Medium·三镜] 时钟漂移、版本归因与锁保护**：造数与查询窗口统一锚定固定基准日（近期数据散布 14 天，避免隔天/跨月变空查询）；After 固定为 `e6f7a8b9c0d1`；报告读取 `SHOW server_version`；迁移内置 `SET LOCAL lock_timeout = '15s'` 防无限锁等待，修正 `DROP INDEX` 的 `ACCESS EXCLUSIVE` 锁说明并删除「亚秒级」承诺
- **[Medium·三镜] 回归测试与脚本健壮性**：落库校验补 `column_names` 有序列比对；免 Sort 测试取消 `enable_seqscan=off`，遍历整棵计划树排除 `Sort`/`Incremental Sort` 并断言 `Backward` Index Scan，测试行用显式 ID 不消耗开发库序列；模型断言只锁定本切片 7 索引；`CREATE DATABASE` 用随机后缀并紧随设置清理标记，失败也删库；基准脚本检查改用显式异常防 `-O` 剥离；产物目录追加 PID 防冲突
- **[终审·三镜] 迁移子进程隔离与零泄漏**：`run_alembic` 显式 `-c server/alembic.ini` 并清除 `ALEMBIC_CONFIG` 环境变量（防指向部署库配置），异常只报 revision + 退出码、不拼接 stderr（根除含空格/`%40`/空用户密码的泄漏面）；测试品类同样改用显式主键零序列消耗
- **部分驳回**：pytest 内另建临时库跑迁移往返、无 `alembic_version` 时强制失败——单测沿用 `test_zz_db_safety.py` 的 `create_all` 兼容约定，迁移往返由 TESTING.md 部署流程与实跑覆盖；未筛选库存首页需全局 `created_at` 索引才能免排序，12 万行 42ms 暂符合 V1 预期，记录为已知边界

## [0.19.0-engineering-tooling] - 2026-12-11

### 工程化
- **codex 三镜审查脚本化（`scripts/review.sh`）**：`--intent` + `--base HEAD|--staged` 一键生成送审 diff 并调用 `codex exec -s read-only`；内置 skeptic / architect / minimalist 三镜提示词模板，支持 `--jobs 1|3`（默认串行防内存压力）、`--timeout`（默认 1200s，超时/非零退出/空产物显式判失败）、`INT/TERM/EXIT` 子进程回收；提示词经 `- < prompt_file` 走 stdin，规避 Windows argv 长度上限；产物统一落 gitignored `.reviews/<ts>/`
- **全链路验收模块化（`scripts/verify-orders.sh` + `scripts/verify/*.sh`）**：469 行单文件按业务域纯搬迁为 9 个顶层 `source` 分段（infra / orders / ledger-inventory / outbound-idempotency / addresses-session / agent-llm / site-categories / test-suites / llm-live），业务断言零改写；主入口统一持有四字段 `restore_llm()` 与 `cleanup()` EXIT trap，修复原先三次 `trap` 互相覆盖与中途失败临时文件泄漏；`70-test-suites.sh` / `90-llm-live.sh` 显式重置 cwd，修复 `VERIFY_LLM_LIVE=1` 在 `admin/` 目录下找 `.venv` 的潜在缺陷
- **PostgreSQL 原子备份模板（`scripts/db/backup-postgres.ps1`）**：兼容 Windows PowerShell 5.1（UTF-8 BOM）与 PowerShell 7；支持 `-WhatIf` 预演、`pg_dump.exe` 多路径自动回退探测、从 `.env` `DATABASE_URL` 逐字段解析连接（密码优先级：显式参数 > `PGPASSWORD` > URL，`finally` 还原、不回显、`--no-password` 防挂起）、独占 `.<pid>.tmp` + `PGDMP` 魔数校验 + 非覆盖原子改名、仅清理 `$BackupDir` 直接子文件中最近 `-Keep` 份（默认 30）精确匹配时间戳命名的本库归档

### 注意事项
- 零 schema 变更、零新依赖、无 UI 改动（U0）；`bash scripts/verify-orders.sh` 入口与尾行 `ORDERS SLICE VERIFICATION PASSED` 契约不变
- 修复 `OPERATIONS.md` 原备份代码块误用 cmd `%DATE%` 语法导致 PowerShell 不可运行的问题，补齐任务计划程序注册示例与恢复前置说明；`.gitattributes` 钉死 `*.sh` LF；`.gitignore` 新增根目录锚定的 `/.reviews/`、`/backups/`、`/logs/`、`.env.*`（保留 `.env.example`）及 `*.dump*`

### 审查修复轮（codex ×3 三镜对抗审查：REJECT → 13 组落地 / 2 项驳回）
- **[High·三镜共识] 10 个 shell 脚本 CRLF 入库**：Python Windows 写入默认转换行尾导致 `pipefail\r` 风险；统一归一化 LF 并新增 `.gitattributes`（`*.sh text eol=lf`）
- **[High·三镜共识] 任务计划程序 `*>` 参数错位**：`-File` 模式下 `*>` 被绑定到 `-EnvFile`、日志路径被绑定到 `-Database`；注册示例改为纯 `-File` 参数并补无人登录账户与日志重定向说明
- **[High·三镜共识] 备份连错实例与误删他库归档**：仅传 `-Database` 原会跳过整条 URL 解析回退默认 5432，现逐字段应用优先级且非法 URL 直接中止；保留策略由 `waste_*.dump` 通配符改为精确时间戳文件名正则，杜绝跨库前缀误删；同秒并发改用独占 `.<pid>.tmp` + 非覆盖 `[IO.File]::Move`
- **[High·三镜共识] 审查排除漏洞与误伤**：`.env.bak`、`admin/.env.production`、`.dump.gz/.bak` 原可进入提示词，现 `.gitignore` 与 `review.sh` 同步覆盖 `.env.*` / `*.dump*` 并去掉 `--binary`；哨兵正则补路径边界，不再误伤 `config.js.example`
- **[High·三镜共识] LLM 快照与统一 cleanup 边界**：首次改写前校验四字段快照；恢复请求加 10s 超时与 HTTP 状态检查，失败保留快照并返回非零；段内恢复核对后解除 EXIT 二次恢复，避免覆盖管理员后续保存；主入口预置空资源变量并逐项加引号判空清理，`kill` 后 `wait` 释放端口
- **[Medium·三镜] 脚本健壮性**：`70-test-suites.sh` 独立 `cd` 防 `&&` 吞错；8010/8012 启动前端口预检 + 轮询子进程存活检查；`60-site-categories.sh` 自清理改走应用 `engine` 杜绝跨库误删；默认验收注入本地不可达的占位 LLM 双 key（引擎 rule 零外网，干净机器无需真实 key 即可跑通，8012 实弹段仍读真实 `.env`）
- **[Medium/Low·三镜] 审查脚本与备份细节**：拒绝重复镜头与非空 `--out` 目录防混稿；INT/TERM 回收并 `exit 130`；末行改 `REVIEW COMPLETED`；`--staged` 提示核对索引版本；`pg_dump` 加 `--no-password` 与魔数 `-ceq` 严格校验
- **驳回登记**：自动 `git add -N` 新文件（不静默改用户索引，改为显式警告）；Git Bash 调 `taskkill //T //F` 强杀进程树（跨平台脆弱，已有单镜超时上限兜底）

## [0.18.0-admin-ops-ledger-inventory-desk] - 2026-12-11

### 功能
- **流水账筛选、分页与 CSV 导出**：`GET /api/ledger` 新增 `date_from`/`date_to`（含首尾整天）、`kind=all|expense|income`、`page`/`page_size`（1..100）可选参数，响应补 `total`/`page`/`page_size`；新增 `GET /api/ledger/export.csv`（UTF-8 BOM + 收支拆列无符号数 + 公式注入前置 `'` 防护，沿用筛选条件、忽略分页、上限 5000 行）。管理端 `/ledger` 新增快捷区间/自定义日期文本/收支分段筛选栏、分页脚与「导出 CSV」按钮（axios blob 下载，规避 `X-Admin-Token` 无法走原生链接的问题）
- **库存流水筛选与分页**：`GET /api/inventory` 新增 `category_id`、`direction=in|out`、`page`/`page_size`，响应补 `recent_total`/`recent_page`/`recent_page_size`；品类结余表与三张汇总卡保持全量净结余口径不变。管理端 `/inventory`「最近流水」升级「出入库流水」，新增品类自绘 listbox（键盘可达）、方向分段按钮与分页脚
- **称重台连续操作与快捷修正**：品类树支持按品类名/大类名搜索；品类行改语义化 `<button>`（键盘可达），选品后自动聚焦并全选称重框；称重框/单价框支持 Enter 入行、入行后清空回焦；点击右侧明细行主体回填品类/数量/手改单价至中栏直接修正（结果未明锁单时禁选品与回填）
- **经营汇总下推 SQL**：台账今日/本月/本周汇总改为 `date_trunc('day', created_at)` 分组 `SUM(amount)` 后 Python 折叠，不再物化全部流水 ORM 行；`GET /api/settlements/today` 改为 SQL `count(*)` + `coalesce(sum(amount), 0)`

### 设计原理
- **跨表分页下推数据库**：结算与卖货两表构造同构子查询 `(ref_id, created_at, kind, amount, method)` → `UNION ALL` → `count(*)` + 排序 `LIMIT/OFFSET`，仅对当前页 20 行批量水化订单明细（复用 `_settlement_memo()` 地址头/手机号脱敏），消除 N+1 与全表拉取
- **零 schema 变更、零新依赖、零新增 hex**：索引与 Alembic 迁移留待独立性能切片用 `EXPLAIN ANALYZE` 验证；日期筛选采用纯文本 `YYYY-MM-DD` + 前端校验，既不违反「禁原生控件」铁律也不引入日历组件；自绘 listbox 与分段按钮复用既有 dir-1 语言

### 注意事项
- 无数据库迁移；旧客户端不带新参数调用行为向后兼容（台账默认第 1 页 20 条，替代原固定截断最近 100 条）
- pytest 206→212 / vitest 62→78 / verify PASSED（新增台账筛选分页、CSV BOM/401、库存方向筛选断言）；U1 证据归档于 `qa/{ledger,inventory,admin-desk}/`（1440×900 与 390×844 实拍，脚本 `qa/shot_admin_ops.py`）
- 已知限制：管理端整体为桌面站长端布局，390px 视口下固定侧栏挤压内容区属既有外壳限制（记录于 visual-qa）；台账 OFFSET 翻页在新单并发写入时可能跨页重复（单站低频场景，游标分页留后续）

### 审查修复轮（codex ×3 三镜对抗审查：REJECT → 12 项落地 / 4 项驳回）
- **[High·三镜共识] 入账在途改单致同键重放不一致**：慢请求 pending 期间仍可点明细回填、删行、切品类与改结算方式，响应丢失后同键重试会携带新重量拿到旧回执。新增统一 `editLocked`（`paying || billLocked || paid`）冻结全部表单与明细操作，并加快照回归测试
- **[Medium·Skeptic] 422 校验数组 detail 误锁单**：FastAPI Pydantic 422 的 `detail` 为数组，原 `typeof detail === "string"` 判断落入「结果未明」分支锁单且隐藏「再开一单」。改为按 4xx 状态与数组 `detail` 提取可修正错误，绝不锁单
- **[Medium·三镜] 未定价预载品类二次入行丢单价覆盖**：回填后 `priceEdit` 被清空，再次改重量入行会丢掉快照单价导致服务端 422；今日无定价品类强制 `edited=true` 携带快照/手填单价
- **[Medium·三镜] 台账筛选/翻页竞态与过期失败覆盖**：筛选请求在途时禁点翻页（杜绝「第 2 / 1 页」）；`reloadSeq` 守卫同时覆盖失败分支，旧请求迟到报错不再污染新筛选结果（库存页同改）
- **[Medium·Minimalist/Architect] 库存品类下拉去掉多余 `fetchCategoryList`**：直接复用未筛选的 `inventory.items`（省掉每次进页四路引用计数查询与静默空下拉）；两个自绘 listbox 方向键从实际聚焦项起步，修复 Tab 后焦点与内部索引分叉
- **[Medium/Low·三镜] 日期边界与汇总口径**：支持单边起止日期；`date_to=9999-12-31` 不再 `OverflowError`；台账日汇总与 `/api/settlements/today` 加上 `< 明日零点` 上界，排除明日回填单
- **[Low·Skeptic/Architect] CSV 健壮性**：导出超 5000 条时按钮明示「导出最近 5000 条」并在下载后提示缩小日期范围；公式注入防护补 `\n` 与全角 `＝＋－＠`；地址头去空格/连字符后再查手机号段，堵住 `138-0000-0000` 绕过
- **[性能·Minimalist] 导出消除二次查询**：UNION 收入臂直接投影 `Sale.memo`，不再对 5000 个卖货 ID 做第二次 ORM 查询；`verify-orders.sh` CSV 断言失败时亦清理临时文件
- **驳回登记**：跨页游标快照、5000 行流式 CSV（单站数据量级过度设计）、跨午夜浏览器时区自动刷新；旧无参默认 20 条替代 100 条（前后端同仓部署，小程序不消费该接口）

## [0.17.0-qa-domain-and-order-tool] - 2026-12-11

### 功能
- **问一问域外行情确定性拦截**：金价/股票/天气/汇率等外部问题在 LLM 调用前直接短路（省 token 且零幻觉），固定引导话术「只熟悉本站的回收价…或点『上门收』『送到站』下单让师傅看货」；系统提示词同步补域外铁律；无品类命中时才拦截，「纸皮多少钱，顺便天气怎么样」不被吞
- **注册只读 `get_order` 工具（0.10.0 留 spec 落地）**：居民可直接问「我的单到哪了」「上次结算多少钱」「单号 R… 好了吗」；支持完整单号 / 纯数字尾号或 id / 状态筛选，不传参返回最近最多 3 单（兼顾最新进度与最近实付）；`_make_order_lookup(db, user)` 严格按 `user_id` 过滤（他人单号/到店散客单无存在性预言），批量查明细+结算（≤3 查询，无 N+1），**不带住址 PII** 进 LLM 上下文
- **规则引擎同步支持查单**：注入 `order_lookup` 后，`answer()` 无需 LLM 即可确定性回答订单状态/实付金额；当日无价目时查单不再被空价目短路误伤；LLM 全挂自动落回同一确定性查单回复
- **引擎纯函数拆分 `_draft_card`**：LLM 成功后提取草稿卡片不再二次触发 DB 查询；订单回复不挂报价卡片
- **小程序问一问页顶部说明微调（U1）**：「AI 报价与订单查询 · 今日价目（日期）」，预览补「我的单到哪了」+「今日金价多少」真实对话

### 设计原理
- 金额与订单状态一律以数据库为准：工具输出直接附中文 `status_text` / `type_text` / `settle_method_text` 供模型照抄，`[]` 在系统提示词中明示为「没查到」，从机制上压缩幻觉空间
- 引擎不依赖 SQLAlchemy/FastAPI：`OrderLookup` 类型别名注入，规则路径与 LLM 工具共用同一份用户级查询闭包
- 真实 MiniMax 预览回归抓到两处体验细节并当场修复：① 模型输出 `**加粗**` / `- 列表` 在纯文本气泡里露星号 → 提示词禁 Markdown；② 带思考链模型 + 订单 JSON 时 `max_tokens=400` 截断正文 → 放宽到 800

### 注意事项
- 无数据库迁移；`client.py` 仅 `max_tokens` 400→800；管理端无改动
- 明细重量展示去尾零（`6.00kg`→`6kg`），仅对含小数点的值裁剪（`Decimal('20')` 防误删成 `2`）
- pytest 206 / vitest 62 / verify PASSED（新增本人查单、按单号查、越权隔离、域外金价 4 组冒烟）

### 测试修复（日期漂移既有缺陷）
- `test_categories.py::test_update_pricing_type_keeps_historical_list_untouched`：原逻辑把当日价目挪到「第一个空闲昨天」，当今天与最近价目隔天（如 12-11 vs 12-09）时，挪过去的列表自己成了最新历史列表导致断言失败；改为挪到「最近一份其他历史列表」之前，无其他列表时对照列表放昨天、fixture 挪到前天

### 审查修复轮（codex ×3 三镜对抗审查：REJECT → 12 项全落地）
- **[High] LLM 跳过 `get_order` 直接编实付金额**：① 命中订单强意图（单号/尾号/我的单/上次结算等）在 `answer_with_llm` / `answer_with_candidates` 层直接走确定性规则查单，不再进 LLM；② 模型未调 `get_order` 却在回复中陈述「实付/实际结算/已完成/单号R…」时抛错降级，杜绝编造金额
- **[High] 中文紧邻单号正则失效 + 裸尾号漏判**：Python `re` 中汉字属 `\w` 导致 `\b` 失效，改用前后环视 `(?<![A-Za-z0-9])R(\d{8})-(\d+)(?!\d)`；新增「单号/尾号 + 1–10 位数字」识别并透传给查询
- **[High] 「上次结算」在 3 笔新待接单后被挤出窗口**：`get_order` 新增 `latest_settled` 参数，直接按 `Settlement.created_at DESC` 取最近一笔已结算单；已结算单 `total_estimated` 置 `None`（结算会覆盖 `OrderItem`，旧预估合计会误导模型）
- **[High] 自由文本 `time_slot` 夹带住址泄漏给 LLM**：仅放行 `09:00-11:00` 类时间窗正则，含地址/电话等杂文本的时段置 `None`
- **[Medium] 调过 `get_order` 的口语查单仍挂草稿卡片**：`_llm_reply` 返回 `(text, get_order_called)`，只要调过查单工具即抑制按件草稿卡片
- **[Medium] `finish_reason="length"` 截断回复被当成功**：`client.py` 检测到 `length` 直接抛 `ValueError`，金额说一半时落回规则引擎
- **[Medium] 「今天铜期货涨了吗」被品类「铜」子串劫持**：含外部行情/天气词且无明确本地回收询价词（「回收/多少钱/报价」等）时优先走域外引导，不误报废铜价
- **[Low] 规则回复缺上门预约时段 + 空价目分支顺序 + N+1**：`_format_order_row` 补「预约 {time_slot}」并处理已取消单；`chat()` 对订单意图提前返回、免查价目目录；价目查询 outerjoin 父类消除 N+1；测试改用 API 返回的真实 `order_no`（`R…-0001`）并补齐 10 项回归用例

## [0.16.0-ui-polish-and-data-hygiene] - 2026-12-09

### 功能
- **开发库验收残留清理（真机粗糙观感主因）**：删除历史 verify 运行累积的 44 个「验收<ts>大类/叶子贰」测试品类 + 22 条价目——它们曾把小程序首页大类 tab 撑到 24 个、下单页品类列表灌满「验收…叶子贰」，真机首屏即观感崩塌；经盘点无订单/流水/地址引用，纯价目残留，安全删除
- **verify-orders.sh 品类段自清理**：422 断言完成后摘除叶子今日价目并删除叶子+大类（全整数 SQL 谓词，绕开 Git Bash 中文编码坑；API 无价目摘除端点故直删行），验收品类不再累积，开发库可无限重复跑
- **预览脚手架 PREVIEW_BASE 环境变量**：4 个 build-previews 脚本支持 `PREVIEW_BASE` 覆盖默认 `localhost:8000`——0.14.0 起 mock 闸默认关闭，预览可指向独立启动的 mock-enabled 实例（:8001），不与真机测试服务（:8000）互相干扰
- **新增 `qa/shot_impl.py`**：Python Playwright 逐页截图（375×812），实现预览 + 原型展示板一键出图，补齐「真机宽度下逐页对照」的截图工具链（Node 侧无 playwright 包，走本机 Python）

### 设计原理
- 「页面粗糙」拆解后大头不是 WXSS 而是**数据**：8 个版本的功能验收在同一开发库累积测试品类，视觉债以数据污染的形式呈现在用户首屏——先清数据再谈像素，顺序不能反
- 每页实现与 dir-1 原型（留白信任方向，2026-11-25 用户选定）逐页截图核对（home/sell/orders/detail/mine/ask 六页）：清理后全部回到原型观感，无需 WXSS 改动；原型「手写便签批注」为示例文案无数据源，维持未实现（prices-rework visual-qa 记录在案）
- 视觉回归工具链补全：结构/行为 mjs 套件（14 个）覆盖不了「看起来像不像原型」，截图流水线成为逐版本可重复的对照手段

### 注意事项
- 一次性清理只删了「验收%」品类及其价目；结算单/流水里的「验收出库」memo 记录是正常经营流水语义，保留
- verify 自清理段在 422 断言**之后**执行——删除守卫的负向断言（大类带子类 422 / 有价目引用 422）语义不受影响，新增删后 404 断言兜底
- pytest 173 / vitest 62 / verify PASSED / 验收残留 0，全绿

### 修复轮（非对抗审查，真机测试暴露的连锁问题）
- `test_llm_fallback.py` / `test_agent.py` 共 3 处 `Settings(...)` 构造补钉 `mock_login_enabled=True`：这些用例 `_patch_*_settings` 会**替换** conftest 的依赖覆盖，未传字段回退读根 `.env`——真机调试把 `.env` 的 `MOCK_LOGIN_ENABLED` 改 false 后 13 个 LLM 用例 401；显式钉值后测试重新 hermetic（0.14.0 conftest 修复的同款坑在 per-test 构造漏网）

## [0.15.0-sale-idempotency-reconciliation] - 2026-12-09

### 功能
- **卖货幂等键（0.11.0 审查登记项）**：`POST /api/sales`（管理员鉴权）支持 `idempotency_key`（≤64 字符，strip/NUL 校验与结算幂等键同规约）；同键重试重放原卖货回执——网络重试/双击不再重复 Sale+出库双写，重放优先于结余校验（拿回原成功结果而非 422）；并发撞唯一约束回退重放（settlements 同款 `_replay_by_key`/`_is_key_conflict` 形态）
- **flow.sale_id 对账外键**：卖货出库流水挂 `sale_id`（与 `settlement_id` 同形），库存页 recent 行透出——每笔出库可回溯到卖货单
- **计价方式变更存量守卫**：已有库存流水（kg/台）的品类改计价方式 → 422「请先清空库存」，与既有「未完成订单」守卫叠加，杜绝结余口径静默错乱
- **admin 卖货弹窗**：弹窗打开生成幂等键（`crypto.randomUUID`，旧内核降级 16 位 hex），失败重试复用同一键；按钮提交期禁用已有，无视觉变化（U0）

### 设计原理
- **与结算幂等键同构复用**：同一套「先查键 → 校验 → 落库 → 唯一冲突回退重放」顺序已在 0.11.0 验证过竞态，不发明第二套
- **sale_id 只落库+透出，不改读模型**：库存聚合仍按品类汇总，对账是管理端事后审计诉求，不影响热路径
- **改型守卫与订单守卫同款**：把隐性断链变成明确拒绝，错误信息直接给操作路径

### 注意事项
- **迁移**：`alembic upgrade head`（d5e6f7a8b9c0）；两列均可空，存量数据零影响；downgrade 有防护（存在带键卖货或挂 sale_id 流水时拒绝）
- 测试基线：pytest 167→171（+4 卖货幂等/守卫用例）；vitest 60→61（+1 幂等键复用用例）；mjs 14 不变；verify PASSED（新增同键重试不双减 + sale_id 断言段）
- 已知限制：幂等键无 TTL/去重窗口（与结算键一致，键空间由客户端 uuid 保证）；出库流水删除顺序需注意 FK（test_ledger._clear 已修正为先删流水）

### 审查修复轮（0.15.0 三镜对抗审查：3 high 共识 + 7 中低，12 落地 / 4 驳回）

**High（三镜/两镜共识）**
1. **改单重试误报**（三镜 high）：响应丢失后站长改金额/方式重试 → 旧回执被报成新金额。服务端重放前比对已存回执，同键异参 → 409；admin 入账提示改按服务端回执构建；提交期间锁定全部表单控件
2. **并发同键裸 500**：`db.flush()` 在 try 外，撞唯一约束 500。flush 移入异常处理（与 settlements 同款兜底）
3. **关窗重开换键双记**：未确认入账暂存 sessionStorage（键+请求体），重开弹窗恢复原键原单可原样重试；点「取消」= 显式放弃才清暂存，点遮罩关闭 = 结果未明保留

**Medium**
4. 同键重试 422 窗口：首单在查键与查结余之间提交时，重试先复查键再重放（settlements 409 复查同款）
5. seed_categories.py 绕过存量守卫静默改型 → 脚本与 PUT 同规约（有流水跳过改型并提示）
6. 降级竞态：downgrade 先 `LOCK TABLE sales, inventory_flows` 再计数；DEPLOYMENT 回滚步骤补「先停 uvicorn」
7. verify 幂等段并入既有出库块（同键重试断言挂在首单 before 快照上，堵「拿上轮回执假通过」）；路由文档笔误 `/api/admin/sales` → `/api/sales`
8. sale_id 对账不止于 API：库存页最近流水行显示「单 #id」

**Low**
9. 存量守卫文案死路修正：「请先清空库存」→「请新建品类，或保持原计价方式」（卖至零结余历史流水仍在）
10. vitest 幂等键正则兼容 `sale-` 降级形态；mjs sessionStorage 跨用例隔离；pytest 补 409 同键异参与 strip 同键重放用例

**驳回登记**：异键并发超卖（两标签页同时读结余——0.11.0 已裁定为单管理员低并发容忍）、幂等基础设施提前抽象（等第三个入口）、flow 双外键 CHECK 约束（当前写入方单一，无违例者）、ledger 行透 sale_id（读模型范围扩张，库存页已够对账）

## [0.14.0-session-token] - 2026-12-09

### 功能
- **会话凭证加固（V2 首位，0.13.0 三镜一致 high 的驳回登记项落地）**：裸 `X-Openid` 直传头移除，受保护端点（订单×4/地址×3/问一问×1）只认 `Authorization: Bearer <token>`；token 为纯 stdlib HMAC-SHA256 签名（`v1.b64(payload).b64(sig)`，payload = openid+iat+exp，7 天有效），无状态无表无迁移，吊销 = 轮换 `SESSION_SECRET`
- **登录回执扩展**：`POST /api/auth/login` 从 `{openid}` → `{openid, token, expires_in}`；session_key 依旧不落库不进响应
- **密钥闸**：`SESSION_SECRET` 未配置 → 登录与 Bearer 端点同返 503（不静默降级回裸 openid）；`SESSION_TTL_SECONDS` 默认 604800 可覆盖
- **mock 开发并行**：`Authorization: Bearer mock-xxxx` 免验签直通（`mock_login_enabled` 闸保留），DevTools 秒进与 10 个测试文件、verify 脚本的迁移成本归零——16 处头常量整体从 `X-Openid: verify-smoke-user` 迁为 Bearer mock 形态
- **小程序凭证双键**：`session_token`（请求唯一凭证）+ `openid`（展示锚）；F8 迟到 401/F11 异常成功体/F12 mock 残留清理全部改按凭证键；登录回执缺 token 的旧形态明确拒绝
- **verify-orders.sh**：uvicorn 注入确定性 `SESSION_SECRET`；新增伪造/无凭证/旧头 → 401 断言 + 现场签发 Bearer 完整走一单（下单→mine→取消）正通道

### 设计原理
- **无状态签名而非会话表**：单店单管理员，无逐用户吊销诉求；无表 = 无迁移、无清理作业、无新查询面；应急吊销由整钥轮换承接（DEPLOYMENT 文档化）
- **mock 也走 Authorization 头**：头名全站只此一个，服务端按 `mock-` 前缀分流免验签——避免双头并存的双解析面，开发与生产形态同构
- **503 而非临时密钥兜底**：未配密钥时显式失败，杜绝「临时密钥被误带上线、重启全员掉线」的静默事故

### 注意事项
- **升级迁移**：旧版小程序缓存的 openid 会 401 → 自动跳登录页重登一次即可；服务端必须先配 `SESSION_SECRET` 再发版；**服务端回滚 V1 前须确认 `MOCK_LOGIN_ENABLED=true`**，否则新版客户端全量 401
- 测试基线：pytest 156→165（新增 test_session_token 7 用例 + 登录/闸/Bearer 端到端）；mjs 13 不变（内部断言升级）；vitest 60 不变；verify PASSED
- `SESSION_SECRET` 与 `ADMIN_TOKEN` 同级保密，只入 gitignored .env
- 已知限制：无逐用户吊销（整钥轮换）；token 过期即 401 走现有重登流，无刷新端点

### 审查修复轮（0.14.0 三镜对抗审查：3 high / 6 medium / 3 low 共识，全部落地）

**High（三镜/两镜共识）**
1. **mock 闸默认关闭**：`mock_login_enabled` 默认 `True` → `False`（防生产漏配开免验签旁路）；conftest/verify 脚本/根 .env 三处显式钉值，测试与冒烟不再继承机子 .env
2. **HTTPS 前置**：真实登录部署必须终结于 HTTPS（凭证 7 天可复用）；DEPLOYMENT 拓扑段加醒目要求，DevTools HTTP 仅限 mock 开发
3. **成对升降级文档**：0.14 客户端只发 Authorization、V1 服务端只认 X-Openid，双向不兼容——迁移段重写为「服务端+客户端成对回退」，仅切 mock 闸救不回任一向

**Medium**
4. 登录守卫前移至 `_exchange` 之前（code 一次性，不得先烧再 503）+ 空白密钥 strip 校验 + 非正 TTL 503（F-suite 新增用例证明 `_exchange` 未被触碰）
5. qa/ 三个预览生成器（ask/mine/orders-flow）X-Openid 残留 → `Bearer mock-preview-user`
6. mock 老客户端升级沿用过期缓存 openid 换身份（订单「丢失」）→ `ensureLogin` 兼容 0.13 单键缓存；反向清除 mock 模式残留的真实签名凭证（本地空密钥验签必 503）
7. 登录双键写入原子化：二次写库抛错 → 清双键 reject，杜绝半写登录态
8. verify 冒烟钉 `MOCK_LOGIN_ENABLED=true SESSION_TTL_SECONDS=604800`；`BOID` 断言改数值精确比对（子串 `:42` 曾可误配 `:420`）

**Low**
9. `Authorization` 方案名大小写不敏感（RFC 9110：`bearer`/`Bearer` 等价，凭证字节原样）
10. mjs 用例双键同播 + 断言传请求实际带 `Authorization: Bearer` 头（曾单键播种致清理断言空转）
11. ~~intent 文档 payload 键名~~ 驳回：仅审查输入文档笔误，发行实现 issuer/verifier 自洽

**驳回登记**：TTL 上限（无第二个用例）、fixtures 全改签名凭证（过度设计，钉值即可）、iat 键无用论（签发/审计语义自洽）

## [0.13.0-real-login-llm-providers] - 2026-12-09

### 功能
- **真实微信登录**：服务端 `POST /api/auth/login`（code2session，httpx timeout 8s；未配置凭据 503，errcode 40029/40163/45011 → 422 透传 errmsg，其他 errcode/网络错 → 502；session_key 不落库不返回不记日志，响应只露 openid）；小程序新增登录页 `pages/login/login`（品牌名+Slogan+微信一键登录按钮，loading/toast 态），`auth.js` 拆 mock/真登录双分支（`loginWithWechat()`/`clearLogin()`），`app.js` onLaunch 三路分流（mock→ensureLogin / storage 命中→直接用 / 否则跳登录页），`request.js` 401 时清 openid 并跳登录页；`mock_login_enabled` 服务端开关控制 mock- 前缀 openid（默认开，关闭即 401）
- **LLM 多供应商（MiniMax 主 / DeepSeek 备 / 规则兜底）**：`SiteSettings` +4 列（`llm_provider` CHECK IN minimax/deepseek/rule、`llm_primary_model`、`llm_backup_model`、`llm_auto_refresh`，迁移 c4d8e2a61f09）；key/base 只走 .env 不落库；独立 `/api/admin/llm` 端点（GET/PUT settings 只回 configured 布尔、绝不外泄 key；GET /models 从官方 OpenAI 兼容 /v1/models 拉取并过滤 embedding/moderation 等非 chat 项，24h 进程缓存）；引擎主备降级链 `answer_with_candidates`（主失败记日志→备→全失败回规则引擎，`agent.chat()` 改走 Depends(get_settings) 修复 0.10.0 起 DI 旁路）；模型解析顺序：用户指定 > 官方最新（auto_refresh）> 静态默认（MiniMax-M4）
- **管理端设置页「问一问引擎」区块**：供应商三选自绘 radio（未配置 disabled+提示：119元token套餐/纯API按量/不花token）、主备模型输入（留空=默认最新）+ 官方模型建议 chips 点击回填、自动拉新自绘 switch（慎开警告）、key 配置状态行、刷新可选模型/保存引擎配置按钮；保存走独立 PUT 与站点信息互不误踩
- **测试**：pytest 129→156（test_auth_login 6 + test_llm_fallback 10 + test_site_llm_fields 9 + mock 开关并入 + 修复轮新增 5）；vitest 52→60（settings-llm 9 用例）；mjs 12→13（test-login-page 全链路 + F8/F11/F12 回归）；verify-orders.sh 新增登录契约段（503/422）、LLM settings 断言段（rule 前置+全字段快照恢复、'sk-' 不外泄）、`VERIFY_LLM_LIVE=1` 真实外网段（假 code→422 透传、两家 /v1/models 非空）

### 审查修复轮（2026-12-09，codex ×3 判定 CONTESTED）

- **F2（high）**：静态默认 `deepseek-chat` 已于 2026-07-24 官方停用 → 改 `deepseek-flash`（2026-12-09 实测在列）；此前 MiniMax 故障时备用必败
- **F3**：ChatClient 工具续轮丢 `reasoning_content`（MiniMax-M4 要求、DeepSeek 思考模式缺省 400）→ 续轮 assistant 消息回传该字段 + 单测钉死
- **F4**：verify 脚本只还原 provider、清空用户已配模型/开关，中断还留 rule 在库 → 全字段快照 + EXIT trap 恢复 + 恢复后逐字段断言
- **F5**：设置页切换主用供应商会把两个模型名发给错误的对方 → 切换即清空双模型槽（留空=默认最新，chips 重选）+ 单测
- **F6**：问答链主备串行前先解析两家模型，故障备方目录超时拖累健康主用 → 候选工厂惰性化（备方模型解析/client 构造推迟到主用失败后），新增「主用成功不构造备方」单测
- **F7**：手动刷新命中 24h 缓存拿不到目录变更；设置页两家全成全败 → `/models?refresh=1` 旁路缓存（含缓存穿透测试）+ 设置页两家独立获取、失败方提示、成功方结果保留
- **F8**：迟到 401 清掉刚登录的新身份再踢回登录页 → request 记录发请求时会话版本，身份已变则不清不跳 + 双路径单测
- **F9**：httpx INFO 日志记录完整 URL（code2session 的 AppSecret/code 在查询串）→ main.py 启动提级 httpx logger 到 WARNING
- **F10**：微信回数组/数字 openid、models 回 `data:null` 裸抛 500；坏目录还缓存 24h → 结构校验映射 502、坏结果不缓存 + 三组单测
- **F11**：登录 200 但 body 为 null → Promise 挂死页面卡「登录中」→ 成功体 shape 校验，异常 reject + 单测
- **F12**：mock→real 切换沿用旧 mock 身份缓存 → `cachedIdentity()` 统一判断（app.js 与登录页共用），真实模式见 mock- 前缀即清 + 单测
- **F13**：SDK 默认重试 2 次，主备串行最坏 ~90s 超小程序 60s 预算 → ChatClient timeout 15→12s、max_retries=1（最坏 ≈48s）
- **F14**：DEPLOYMENT.md/.env.example 仍写 OPENAI_*，升级静默失 LLM → 文档迁移段 + 新变量表
- **F15/F16**：chips 回填测试补值断言；保存中禁用模型输入/开关/radio 防回包覆盖新编辑
- **驳回登记（V2/不修）**：业务接口凭 X-Openid 无服务端会话凭证（V1 单店局域网计划内简化，**V2 加固首位**：换码签发可核验会话）；单例 upsert 并发撞主键（site.py 同先例）；DeepSeek 目录未承诺 newest-first（留空语义靠 auto_refresh+静态兜底，用户可手动指定）；真机换码/备用带工具实聊属用户侧冒烟；clearLogin/answer_with_llm 包装清理

### 设计原理
- **LLM 配置独立端点而非扩 /api/site**：站点 PUT 单例全列覆写，两区块同端点会互踩；GET /api/site 公开，LLM 字段不该公开——独立 require_admin 路由零副作用
- **provider 语义 = 主用供应商**（另一家自动为备）而非 auto/minimax/deepseek 三分支：用户心智「主用谁」直接映射配置，备链自动成立；rule = 纯规则不花 token
- **模型不写死**：留空 = 各家默认最新（官方 /v1/models 实时取），auto_refresh 提供第二道保险；静态 DEFAULT_MODEL 只是离线兜底（MiniMax-M4，2026-12-09 实测官方列表最新）
- **登录页 + MOCK 并行**：DevTools MOCK_LOGIN=true 秒进不受影响（mjs 全绿保证），真机走登录页；服务端 mock_login_enabled 开关让上线时可一键关 mock

### 注意事项
- **凭据铁律**：真实 AppID/AppSecret 与 MiniMax/DeepSeek key 只入 gitignored 根 .env，绝不提交推送（tracked 扫描干净，值不落入任何入库文件）；AppSecret 正式启用前建议重置；小程序真 AppID 走 gitignored project.private.config.json（9200e8f），tracked project.config.json 保持 touristappid
- **llm.py PUT db.commit() 逃逸测试事务回滚**（与 site.py 同先例）：测试断言默认值前须显式归位 site 行（`_reset_site_row`/`_set_site`），LLM 路径测试不依赖库内现状
- **pydantic-settings 会读根 .env**：测试构造 Settings 必须显式清空 wechat/minimax/deepseek 字段，否则真实 key 泄漏进测试（实测曾打到真 MiniMax API）
- 真机冒烟（真 code 换 openid、MiniMax 真实对话）为用户侧事项，约定不代办
- code2session 外网依赖：局域网不可达时 503/502 语义明确，MOCK 路径不受影响

## [0.12.1-brand-yesterday-barn] - 2026-12-09

### 功能
- 品牌定名「昨日仓」（用户注册真实个人小程序并配置后台，名称/简称均为昨日仓）：站点默认名、管理端标题与侧边栏、设置页占位、小程序兜底常量、README/PRODUCT_SPEC 系统名全量更名「昨日仓（· 废品回收站数字化系统）」；开发库 site_settings 单行同步更新

### 设计原理
- 「青山回收」为原型期假设占位（wiki 待确认问题项），借真实小程序注册定名收编；「青山区」为地址非品牌，不动

### 注意事项
- 历史制品不改：design-demos 原型基线、qa 历史截图/预览、已应用迁移（50bc1cd6309e 默认行）、CHANGELOG 历史条目、docs/superpowers 计划文档
- admin/dist 为构建产物，下次 build 自动更新

## [0.12.0-order-form-category-id] - 2026-12-09

### 功能
- 小程序下单页选品全链路改 category_id 主键（0.9.0 接受项回填）：`_picked`/`_priceMap`/wxml dataset 由品类名键改为 id 键（值补 `category_name` 供报错/预填文案反查）；问一问草稿预填按 `category_id` 命中，同名品类不再串行（单测同名双「纸板」夹具钉死）；预填提示只报预填品类名（原 join 全部已选名）
- 旧版脏 storage（仅 `category_name` 无 id 的 `sell_prefill`）静默丢弃，与「价目已换」同语义；预填 id 不在价目同样静默不填
- verify-orders.sh：问一问段新增 `card.category_id` 整数断言 + 「属于当日价目 id 集合」E2E 契约校验（card→预填→下单 的 id 环节）；登记 `test-sell-prefill.mjs` 页面级预填测试（同名夹具 + 脏 storage + 价目外 id + dataset.id 链路）
- 测试基建修复：`test_update_pricing_type_keeps_historical_list_untouched` 改「往回找第一个空闲历史日期」——原写死昨天，跨天后与 verify 脚本残留价目撞唯一键（日历翻转 flake，与代码无关）

### 设计原理
- id 是标识、名字是展示：0.9.0 的「叶子名全站唯一 422」从选品正确性技术兜底降级为数据卫生约束（**保留**，理由见注意事项）；下单链路从此不再依赖名字唯一
- 服务端与 ask 页零改动：`CardOut.category_id`/`OrderItemIn.category_id` 早已存在，ask.js 预填已双写 id——name 键只在 sell 消费端，改造收敛为纯小程序侧 + 两处注释口径
- 无表迁移、无服务端行为变更；回滚 = 撤代码

### 注意事项
- **422 同名约束保留**：展示歧义不随 id 化消失（价目表/结算台/问一问回复 `_line` 全按名展示，代码不串人眼会串）；seed 全局 upsert 按名，解除会撞二义性；问一问 containment 同名必双命中致单命中出卡逻辑失效；保留零成本。`categories._check_name_taken` 注释已改写约束存在理由，勿误删
- 同名不串的证据在单测夹具层（API 层 422 造不出同名叶子），verify 用 card.category_id 契约断言替代链路级覆盖
- 预填 msg 微行为变更：全部已选名 join → 只报预填品类名（更简洁准确；如需零行为差可一行回退全量反查）
- wxml `data-id` 数值插值在 dataset 为 Number、JS 对象键强转字符串，两侧强转一致（数字 id 夹具钉死）
- JS 对象整数键枚举按数字序（`_picked` 键序即 id 序，与旧 name 键的字典序不同）——仅按键序渲染的场合可观察，已文档化不修
- U0 变更（无视觉变化）：无需 UI_CONTRACT/截图证据

### 对抗审查修复轮（2026-12-09，PASS：无 high；4 medium + 3 low 接受，4 项拒绝登记）

- **A** `order-form.js applyPrefill` 加固：预填 id 校验 `Number.isInteger && >0`、命中用 `hasOwnProperty`（挡 "constructor" 继承属性与数组下标强转）、数量 `Number.isFinite && >0`（挡 "2kg" parseFloat 前缀截断）——5 个新单测用例钉死
- **B** verify-orders.sh 问一问段断言升级为严格契约：`type(cid) is int`（Python `isinstance(True, int)` 为真，须 `type() is` 排除 bool 蒙混）+ 精确匹配「旧空调」唯一行比对 id；命令替换传参不用共享临时文件。实现时踩坑并修复：该段最初用 `json.load(sys.stdin)`，Windows 控制台 stdin 默认 GBK 把 UTF-8 中文名解码坏导致过滤恒 0——**heredoc 读 JSON 一律 `sys.stdin.buffer.read().decode('utf-8')`**（脚本既有段全部如此，新增段勿破例）
- **C** `check-structure.mjs` 加 wxml 静态锚点：bindtap/bindinput 行必须带 `data-id`、禁 `data-name=` 残留、movers `wx:key` 必须为 `category_id`——防 wxml/js 键口径再次漂移
- **D** `test_categories.py` 历史价目夹具改挂 `_latest_price_list` 实际选中的列表（effective_date 最新且 < today）：原夹具挂在游离列表上，删 today-guard 回归根本照不到
- **E** sell.js 预填改一次性消费（onLoad 取出即 `removeStorageSync`）：原实现 onShow 每次重读，脏 storage 反复预填、退出重进再次落单——与「问一问跳转是一次性草稿」语义对齐
- **F** `topMovers` 输出补 `category_id`，movers 列表 `wx:key` 用 id 而非索引
- 拒绝登记：第二次预填 onShow 不消费（一次性消费后为继承行为，非缺陷）；数字键排序（见上注意事项，文档化）；测试瘦身/注释重复/死 unit（打磨项，登记不修）

## [0.11.0-sale-outbound-idempotency] - 2026-12-08

### 功能
- 卖货登记扩展为可挂品类的出库：`POST /api/sales` 可选 `category_id + weight/quantity`（计价方式↔weight/quantity 互斥校验镜像结算台），挂品类时**同一事务**写 Sale + InventoryFlow(direction="out")——卖货即减库存，一笔两账；不挂品类保持 0.5.0 纯记账行为，payload 向后兼容
- 结余守卫：出库超出当前净结余 → 422（结余措辞提示），Sale 与出库流水均不落库
- 库存聚合改净结余口径：结余 = SUM(in) − SUM(out)（CASE 表达式），汇总三格同口径；「最近入库」更名「最近流水」双向展示（limit 20），行首 出库/入库 文字方向标；表头「最近入库」→「最近变动」
- 结算幂等键：`settlements.idempotency_key` 可空唯一列（迁移 `7a3c9f2e1b04`）；请求带 key 时检查前置——命中即返回原 SettlementOut（网络重试从 409 变成功重放，散客开单不再重复入账）；flush+commit 包 IntegrityError 兜底（并发竞争重取胜者结果，限定 SQLSTATE 23505 + 约束名 `uq_settlements_idempotency_key`）；空白 key 视同未传；key 含 NUL 字符 422
- 管理端：卖货弹窗新增「出库品类（可选）」自绘下拉（禁原生 select 铁律）+ 按计价方式出 称重/数量 输入 + 后果提示（挂品类时按钮明示「入账并出库」）；结算台账单生命周期幂等键（仅账单清空时轮换，失败重试同键重放）；结算结果未明（无响应错误）时账单锁定——禁改单，只允许原样重试或再开一单
- verify-orders.sh 追加两段：卖货出库回环（净结余差值 −0.50、出库流水 direction=out、超结余 422）+ 结算幂等回环（同 key 重放同单号）；pytest 115 → 129，vitest 43 → 52

### 设计原理
- 幂等键全局唯一而非 (key, order_id) 复合：散客 order_id 为 NULL，Postgres unique 视 NULL 互异，复合约束护不住最需要护的散客重试；UUID 碰撞可忽略
- key 检查先于订单状态校验：重试的语义是「拿回原成功结果」，409（订单已 done）对自动重试是错误信号
- 净结余用 CASE 而非 WHERE 过滤：出库后品类仍须在聚合中（结余变小而非消失）；HAVING last_in_at IS NOT NULL 保留 0.8.0 的纯出库排除守卫（防 last_in_at NULL 渲染 500）
- 结余守卫走同事务 SUM：单管理员低并发可接受（同 inventory.py 读模型 READ COMMITTED 取舍，0.8.0 已裁定）
- 一笔两账沿用三账同源：Sale 与 out-flow 单 commit 点，无中间态

### 注意事项
- conftest 单事务架构测不了 IntegrityError 竞态与 READ COMMITTED 偏斜：竞态代码保持最小对称（预查→插入→捕获→重取），已由对抗审查重点核验
- 纯出库品类（API 已不可能造出，仅手插数据）仍不进聚合但会出现在最近流水；负结余仅可能来自直接 DB 操作，stockText 显示为空
- 幂等键生成 `randomUUID` 仅安全上下文可用，LAN HTTP 管理端（如 `http://192.168.1.10`）走 `getRandomValues` 兜底（0.11.0 对抗审查修复）
- **0.11.0 对抗审查修复轮**（codex ×3，判定 CONTESTED → 全项修复/登记，详见 `review2-verdict.md`）：并发 flush 兜底覆盖、上门单 409 前 key 复查、DeskView 非安全上下文兜底、结果未明锁单、IntegrityError 按约束名归因、计量必挂品类 422、品类加载失败可重试、下拉 Enter 按聚焦项选中、「最近变动」列回「最近入库」、NUL key 422、单元件净额测试、390px 证据重拍
- **登记不修**（审查驳回，留后续切片）：改计价方式存量搁浅守卫（0.9.0 既有）、卖货 sale↔flow `sale_id` 外键对账加固、卖货响应丢失重试幂等（与结余竞速同属单管理员低并发容忍）、售罄品类仍计「在库品类」打磨
- 迁移先行于代码部署（DEPLOYMENT 既有顺序）；已验证 upgrade → downgrade -1 → upgrade head 往返
- 0.8.0 接受项「结算重试幂等键」与 PRODUCT_SPEC V2 非目标「出库/销售减库存」本切片回填完毕

## [0.10.0-agent-llm] - 2026-12-08

### 功能
- 问一问接真实 LLM（OpenAI 兼容，默认 DeepSeek）：`ChatClient`（openai SDK，timeout 15s / max_tokens 400 / temperature 0.3，client 可注入）+ tool 本地执行循环（max_rounds 4，结果以 tool 消息回灌续轮）
- `answer_with_llm(message, items, client)`：system prompt 铁律（报价必须调 `get_today_prices`、禁止编造价格、以实际称重日价为准、简短口语）；只注册 `get_today_prices` tool（`get_order` 留 spec 不注册）；tool 查价走双向 containment 匹配（「铁」⊂「废铁」也能命中）；LLM 只出文案，按件草稿卡片仍由规则 `_match`/`_parse_qty` 生成（金额不经过 LLM）
- router 接线：`OPENAI_API_KEY` + `OPENAI_BASE_URL` 均非空走 LLM，否则纯规则引擎；`ChatOut{reply, card}` 契约与小程序零改动；`.env` 填入 key 即启用
- 兜底语义：LLM 任何异常（超时/5xx/解析失败/空响应）→ `logging.warning` + 回退规则引擎 `answer()`，接口表现与未配置一致

### 设计原理
- 价目数据不进 prompt、只经 tool 返回：LLM 无编造价格的数据源；卡片预填金额不经 LLM，关键路径（下单草稿）不依赖 LLM 正确性
- 空价目短路不进 LLM：保持「今日价目还没更新」确定性文案，不产生无谓调用
- 测试零触网：client 注入 FakeOpenAI 造 tool_calls 序列（多轮循环/max_rounds 截断/空响应抛错），router 层 monkeypatch settings + ChatClient 工厂

### 注意事项
- **对抗审查本轮缺席**（用户裁定 2026-12-08）：codex 三镜头审查因系统内存压力中止，本切片未经对抗审查直接交付；后续切片启动时如需补审，diff 基线为本提交
- `get_order` tool 已留 spec 未注册：订单查询语义（居民查自己的单）留待后续切片
- LLM 已配置时的真实回答质量依赖用户自备 key（`.env` 的 `OPENAI_*`），自动验收只覆盖无 key 的规则兜底路径；有 key 的人工冒烟见 TESTING.md
- 无迁移、无表结构变更：纯应用层接线，回滚 = 撤代码 + 清空 `.env` 的 `OPENAI_*`

## [0.9.1-ops] - 2026-12-08

### 功能
- DEPLOYMENT.md 写实：部署目标定为「店里一台 Windows 常开机」（用户裁定），含单机拓扑（PG pg_ctl → uvicorn 8000 → admin 构建产物静态托管 → 小程序局域网访问）、首次部署七步、日常发版、环境变量表、回滚（含 2f3002b828c2 downgrade 防护说明）
- OPERATIONS.md 写实：运行健康检查表、8 条常见事故（401/503/CORS/BASE_URL/迁移/端口/库存）、pg_dump 备份与 pg_restore 恢复命令
- TESTING.md 填实：全套验证命令（107 pytest / 43 vitest / verify-orders.sh / 11 个小程序脚本）+ 最小验证矩阵
- PRODUCT_SPEC.md 填实：受众/核心问题/承诺、V1 must-have 清单与 V2 非目标、居民卖废品 + 站长经营双主流程
- .env.example 补 CORS_ORIGINS 与逐变量注释；wiki file-back（任务/时间线/经验/概览四页从骨架期状态更新到 V1 交付）

### 设计原理
- 文档全部基于本机已验证命令（pg_ctl/uvicorn/alembic/vite），不引入未验证工具链；NSSM 标注可选并给任务计划程序备选
- docker-compose.yml 仅留作 Linux 参考——本机与店里单机部署均为原生服务（禁止 Docker 约束贯穿）

### 注意事项
- 部署文档中 uvicorn 常驻用 Windows 任务计划程序或 NSSM，非仓库文件，换机器时按 DEPLOYMENT 步骤重建
- wiki 位于 ObsidianToWiki-private，不入本仓库；仓库内结论以 CHANGELOG + docs/superpowers/plans/ 为准

## [0.9.0-settings] - 2026-12-08

### 功能
- 站点信息单例：`site_settings` 表（CHECK id=1）+ 迁移 `50bc1cd6309e` 插默认行；`GET /api/site` 公开（缺行回退默认值不 500），`PUT /api/site` admin 四字段全量覆盖幂等（schemas 校验 strip/拒 NUL/长度上限）
- 品类管理 API（整组 admin）：平铺列表带 `has_refs`/`child_count`（价目/订单明细/库存流水/子品类四路 group-by 同源，GET 置灰与 DELETE 检查一致）；新增大类（pricing_type 占位）与叶子（防三级、同名同父 422、sort 递增）；改名 + 改计价方式（PUT 同步当日 price_items.unit kg/台，历史快照不动）；删除仅无引用，否则 422 带构成明细
- 管理端「设置」页真页（替换骨架）：品类管理按 dir-1-admin 模块五原型（分组细线表 + modeTag + 编辑/添加弹窗手写 radio + 添加品类按钮），操作列新增删除（无引用才可删，二次确认，被引用置灰带原因 title）；大类组头可编辑/删除；添加弹窗支持「新建大类」
- 站点信息表单（原型「站长账号」按裁定改造）：站名/营业时间/地址/电话四行下划线输入 + 墨绿实底保存 + 绿色 hint
- 小程序站点信息下沉：`app onLaunch` 拉 `/api/site` 存 globalData；新增 `utils/site.js`（loadSite + siteOf，失败回退 config.SITE 常量）；mine/sell onShow 拉取 setData，orders/order-detail 经 siteOf 取站名；我的页关于区与下单页站点卡新增电话行（有电话才显示）
- verify-orders.sh 扩展：站点信息 PUT→GET 回环（唯一标记 + PUT 401 + GET 公开）；品类全回环（建大类→同名 422→建叶子→改名→定价→改计价同步 unit→has_refs→大类带子类 422→价目引用 422→无引用删除→删后 404）；尾部新增 test-site.mjs；两轮全量 PASSED

### 设计原理
- 站长账号 = 站点信息（用户裁定 2026-12-08）：V1 不做密码管理，管理端令牌为既有准入方式；设置页补齐的是「小程序上展示什么」
- has_refs 包含子品类计数：大类带子类即不可删，前端删除键置灰与 DELETE 422 同源同判
- GET 置灰与 DELETE 检查共用 `_ref_counts(db)`：四路聚合一次查询集，避免两处口径漂移
- PUT 改计价方式只同步当日价目 unit：消除最显眼的 kg/台 计量错位；历史价目与流水快照不动（对账依赖快照）
- 小程序消费点不全等待 onLaunch 异步结果：页面 onShow 各自 loadSite（mine/sell 入 data 即刷新），orders/order-detail 渲染时 siteOf 取值（兜底常量保证首屏不白）

### 注意事项
- seed 幂等 upsert 会复活被删品类（既有行为，接受）：验收脚本一律用唯一标记品类，不用 seed 品类做删除用例
- 品类表无 DB 唯一约束：层级恒两层 + 应用层 422 撞名检查（与 seed upsert 语义共存）
- 设置页三项原型偏差登记 UI_CONTRACT Project Facts：行内无价格、编辑弹窗无单价（定价归价目表模块）、站长账号改站点信息表单、删除按钮为新增
- 小程序电话行为推导登记：dir-1-mp-pages 原型无站点电话行，wx:if 有电话才渲染
- 删除品类为物理删除：仅无引用（价目/订单/库存流水/子品类均为 0）时放行，422 detail 带构成
- 对抗审查（codex ×3：skeptic/architect/minimalist，2026-12-08）修复轮：
  - 修复：改计价方式只同步「真正属于今天」的价目（历史回退列表计量是快照，不再被改写）；存在未完成订单（pending/accepted）时禁止改计价方式（否则称重台按旧快照提交被 422）；删除撞并发 FK 回 409 而非裸 500；站点 PUT 改无条件全列 UPDATE（两并发 PUT 不再拼出混合行）；strip 校验改 mode="before"（" " 不再绕过非空校验）；叶子名收紧为全站唯一（跨大类同名 422——下单页按名选品，同名会选错品，与 seed 全局 upsert 语义对齐）；库存结余改型后双计量并列显示（"50.00 kg · 1 台"）；loadSite 加序号闸（旧响应不覆盖新缓存）；弹窗 radio 改原生 input 透明化（键盘可达、focus-visible 描边）；写入成功后列表刷新失败不再误报失败（重试会撞 422 同名检查）；verify 站点回环后恢复默认单例；visual-qa 去重（canonical = docs/design/qa/settings-u1.md）
  - 接受（记录在案）：定价/设置并发写 unit 竞态（单站长低频，同库存切片裁决口径）；同名并发创建绕过应用层检查（无 DB 唯一约束为设计选择，与 seed upsert 共存）；orders/order-detail 首次渲染可能用兜底站名（下次 onShow 自愈，站名变更低频）；改名/删除按全历史聚合（V1 数据量无感）；前端 UTF-16 长度 vs 服务端码点长度在增补平面汉字边缘场景不一致（实际站点名不会用到）

## [0.8.0-inventory] - 2026-12-08

### 功能
- 结算自动入库：POST /api/settlements 成功（上门单 + 到店散客 walkin 两模式）按明细逐品类自动写 inventory_flows 入库流水——按重品类记 weight、按件品类记 quantity（互 NULL），settlement_id 溯源到结算单，note 为「R… 结算入库」
- 迁移 `2f3002b828c2`：inventory_flows 加 quantity/settlement_id FK，weight 改可空（骨架期建表无业务写入，直接启用）
- 库存聚合 API：`GET /api/inventory`（require_admin）——按大类分组聚合入库合计（func.sum(case(direction=="in")) 过滤，为出库留口）、在库品类/总重/总件汇总、最近入库流水上限 20 条（倒序）；只列有入库流水的叶子品类（inner join）
- 管理端「库存」页（菜单第六项，价目表后）：模块头 + 汇总三格（在库品类 N / 在库总重 X.XX kg 衬线 / 在库总件 N 台墨绿）+ 按大类分组结余表（品类/结余 kg|台/最近入库 今天 HH:mm）+ 最近入库段（note + 量·时间）+ 空态「暂无入库记录，结算成功后自动入库」+ 失败横幅重试（reloadSeq 防旧响应盖新）；样式全走 tokens.css 变量（新增 --error 归并既有 #8a3b2e）
- verify-orders.sh 扩展库存回环：本轮唯一 order_no 锚定 recent 流水断言（1.50kg、direction=in）+ 聚合行非 0 + 401；对累积库可重复跑
- UI 治理 U1 证据 qa/inventory/（impl 截图 + visual-qa + accessibility，inventory-u1 关闭通过）

### 设计原理
- 仅自动入库（范围裁定）：V1 不做出库，sales 卖货保持金额+摘要不动；聚合 direction 过滤为未来出库切片留口
- 库存页无原型（用户裁定 2026-12-08）：dir-1-admin 五模块无库存，版式由 dir-1 留白信任语言 + LedgerView 既有块推导，登记 UI_CONTRACT Project Facts 防误判偏差
- 汇总三格为数量而非金额：库存页语义是「有多少货」不是「多少钱」
- 结算/流水同生共死：Settlement 构造在 409 显式 rollback 分支之后 flush，OrderItem 与 InventoryFlow 同一循环、唯一 commit 点
- inventory_flows 骨架期已建表：本切片零新建表，只加列 + 首次写入

### 注意事项
- weight/quantity 互 NULL 口径：按重 weight 非空 quantity NULL，按件反之；聚合两者恒返回（coalesce 0），前端结余显示按流水数据驱动（quantity>0 → 台，否则 kg），按件行不显示 "0.00 kg"（vitest 断言）——品类改型（seed 可原地改 pricing_type）后历史计量不被隐藏
- 库存页只列有入库流水的品类（WHERE direction="in" 提前到分组前；区别于价目表全量品类语义）；空簿由空态文案承接
- recent 上限 20 条（与流水账 100 条同思路防膨胀）；行内带品类名前缀，同单多品类可区分；接口向前兼容（删该字段前端无感）
- 测试 _clear 必须先删 InventoryFlow 再删 Settlement（新 FK 约束）
- 已知接受（对抗审查裁决）：结算响应丢失后重试会重复入账（幂等键留 V2）；汇总与 recent 两查询在 READ COMMITTED 下极端并发可差一笔（只读看板下次加载自愈，不引第二连接——与 conftest 单事务架构不兼容）；时间戳 naive 无时区为全站既有惯例；390px 视口不保证（桌面站长端）
- 迁移 downgrade 有防护：存在 weight=NULL 行时报错拒绝，不静默破坏按件入库数据

## [0.7.0-agent-ask] - 2026-12-08

### 功能
- Agent 问一问 API：`POST /api/agent/chat` 规则引擎报价问答（V1 确定性，不接 LLM）——品类 containment + 括号别名派生命名（「黄板纸（纸皮）」三种问法均可命中）、多品类并列多行报价、按件品类出草稿卡片（数量解析阿拉伯数字/中文数字，>9 归 9）、未命中 fallback 动态列当日真实大类、当日无价目回退文案
- 小程序 ask 页（按 dir-1 原型 04 问一问）：气泡对话（agent 白底左 / user 绿边右）、打字指示、输入栏（confirm-type=send）、失败气泡"没问成"、发送闸（typing 中禁重复）
- 草稿卡片预填下单：点卡片 → storage 交接 `sell_prefill` → sell 页价目加载完成后 `applyPrefill` 落 picked（价目未加载完不丢、品类已下架静默丢弃），提示"已按「问一问」草稿预填"
- verify-orders.sh 扩展问一问回环（多品类并列、按件卡片、401、201 字 422）
- UI 治理 U1 证据 qa/ask/（impl/proto 并排截图 + visual-qa + accessibility）

### 设计原理
- 规则引擎落 `app/agent/engine.py`（骨架期 `app/agent/` 包内），`client.py`(LLM 封装)/`tools.py`(tool specs) 保持 V1.2 原位不动；V2 换 LLM 只动 answer() 实现，接口语义不变
- 不写死全站别名表：品类树是站长自定义的，匹配跟着价目名走（括号别名派生）
- 草稿仅按件品类（范围裁定 3）：称重重量未知，预估不成立；预填走 storage 不走 query（裁定 4）
- 会话页面本地态不持久化（裁定 2）；报价统一"以实际称重日价为准"（原型原文模式）

### 注意事项
- 消息 1..200 字，超长 422；需要登录态（X-Openid）
- 引擎无跨轮上下文：每轮独立匹配（V1 报价问答够用，多轮留 V2 LLM）
- 打字指示为省略号文本（原型三点动画未做，V1 接受）

## [0.6.0-mine-addresses] - 2026-12-04

### 功能
- 小程序"我的"页（按 dir-1 原型 05 我的）：用户行（52px 圆头像"青"+微信用户）、地址管理（tag chip 列表 + 行内展开新增表单 + ×删除二次确认）、结算记录（真实已结算订单：日期/摘要/衬线绿金额/方式）、关于（营业时间/站点地址）
- 地址簿 API：新表 `addresses` + `GET/POST/DELETE /api/addresses`（本人隔离、上限 10 条 422、tag≤8/text≤120/contact≤40）
- 下单页地址簿选择（按原型 formStyles.addrRow）：上门收时 radio 列表（绿点 scale 动画 + tag + text + contact）+ 末项"其他地址（手输）"，空簿保持手输；提交 address = "text · contact"（addressLine）或手输 trim
- `OrderOut.settled_at`：结算时间随订单返回，我的页结算记录按 settled_at 倒序
- verify-orders.sh 扩展地址簿 CRUD 回环（唯一标记、删后 404、401、settled_at grep）
- UI 治理 U1 证据 qa/mine/（impl/proto 并排截图 + visual-qa + accessibility）

### 设计原理
- addressLine = "text · contact"：与流水账摘要的 `·` 切分协同，联系人电话在流水侧有固定位置
- 不伪造：无手机号授权则不渲染尾号副标题、contact 自输原文不脱敏（原型脱敏为演示数据）
- 删除为有意差异（原型无管理入口）：wx.showModal 确认"删除后下单时不能再选它"
- 手输通道保留（裁定）：radio 末项"其他地址（手输）"+ 空簿兜底，地址簿拉取失败静默落回手输不阻塞下单
- 结算记录=有结算的订单（settled_amount + settled_at 双非空），金额/方式原样映射

### 注意事项
- 地址上限 10 条为服务端硬约束（422 "地址最多保存 10 条"）
- 结算记录暂复用 /api/orders/mine 全量（V1 单量小），量大有独立分页需求时再加专接口
- 自绘 radio 无 role="radio"（沿用结算台裁定）；删除 × 无 aria-label（小程序读屏限制，V1 接受）

## [0.5.0-ledger] - 2026-12-03

### 功能
- 管理端流水账页（按 dir-1 原型模块四）：汇总三格（今日收货支出/今日卖货收入/本月净额）+ 五列流水表（时间 今天/昨天/M月D日、类型、摘要、±¥ 墨绿着色千分位、结算方式）+ 本周收支柱状图（ISO 周一至今，520ms 逐柱生长入场）
- 卖货登记：新表 `sales`（金额/摘要/方式）+ `POST /api/sales`；页头"记一笔卖货"弹窗（衬线大金额输入、摘要、方式 radio、两位小数/非空校验）
- 流水账 API：`GET /api/ledger` 合并结算（支出）与卖货（收入），倒序上限 100 条；今日/本月汇总（净额=收入−支出，可为负）；周序列按日聚合
- verify-orders.sh 扩展卖货→流水账回环（含中文 body 走文件规避 Git Bash 参数编码、401、金额 0 → 422）
- UI 治理 U1 证据 qa/ledger/（impl/proto 并排截图 + visual-qa + accessibility）

### 设计原理
- 卖货登记纳入本切片（范围裁定）：原型有"卖货收入"但出货属库存切片，无收入侧则收支流水不成立；最小实现=一记金额+摘要+方式，按品类出库留给库存切片
- 收货付款摘要=明细摘要+地址头（`·`前段）/"到店散客"，客户姓名电话不进摘要（隐私）
- 金额恒正、方向由 kind 表达；本周=ISO 周一至今（非滚动 7 天）
- "记一笔卖货"入口为有意差异：原型是静态示例数据无录入入口

### 注意事项
- fixture 单事务内 func.now() 同值，跨表同刻流水次序不可断言（生产为独立事务微秒时序，不受影响）
- 流水行上限 100 条，V1 不分页；月份切换不做
- smoke 测试迁到 SettingsView（最后一个占位页）
- 库存流水（InventoryFlow 按品类出入库）、会员体系仍属后续切片

## [0.4.0-admin-desk] - 2026-12-03

### 功能
- 管理端订单看板：三列（待接单/已接单/已完成·今日）、概览行（待接 N · 今日完成 N · 已付 ¥X）、接单/取消（二次确认）/改时间（6 时段循环）/"完成"跳转结算台预载
- 管理端称重结算台：品类树选品 → 衬线大输入称重（单价可手改）→ 明细/合计 → 微信转账或现金 → 确认收款入账（已入账盒 + 再开一单）+ 今日摘要
- 看板 API：`GET /api/admin/orders/board`（含明细供预载）、`GET /{id}` 单查、`POST /{id}/accept|cancel`、`PUT /{id}/slot`——全部条件更新防并发（与用户取消对称）
- 结算 API（填实 501 存根）：`POST /api/settlements` 双模式——order_id=None 到店散客开单（type=walkin、user_id NULL、创建即 done）；带 order_id 上门单称重完成（实际明细整体替换预估、accepted→done 条件更新）；`GET /api/settlements/today` 今日摘要；单价可手改（不写价目表）
- 小程序显示真实结算：`OrderOut` 带 settled_amount/settle_method；列表/详情有结算显示"实付"与结算方式，明细注记"实际称重"
- verify-orders.sh 扩展管理端回环（下单→接单→结算→mp 见实付；散客开单；401）

### 设计原理
- 钱必入账：done 只能由结算产生——看板"完成"不直接改状态，跳转结算台预载该单（原型为直接改状态，有意差异）
- 原型裁定：客户"会员手机号"radio 不实现（V1 无会员体系）；单号统一 R 前缀（不用原型 QS）；"已完成"列=今日有结算的单；取消加二次确认（原型无，不可逆操作防误触）；手写便签不实现
- 到店单按 spec 一单到底无状态流转；结算行金额沿用 half-up 两位小数 + Numeric(10,2) 上限 422
- 行金额运算三端同规则（整数分运算）：server Decimal / mp order-form / admin DeskView

### 注意事项
- 终审加固（对抗审查修复轮）：结算台预载按**今日价目**定价（原把下单快照价当 override 发送，违称重日价）；仅站长手改单价才发 override；?order= 预载失败或路由切换时禁止收款（原静默降级为散客开单）；同品类加入即替换旧行；手改单价两位小数校验；结算合计超 Numeric(10,2) 返回 422；看板 live 列排除今日已结算单（查询竞态）；**取消放开到已接单**（spec 现场拒收，优先于计划裁定⑥）；小程序已结算订单不再标"约/预估"
- 散客单幂等键裁定不修（单站长局域网 + 按钮在途禁用），与下单幂等键裁定一致
- 库存流水（InventoryFlow）、流水账页、会员体系不在本切片；done 卡"详见流水账"指向后续模块
- 老测试文件 `_clear` 补删 Settlement（外键约束，verify 脚本产生真实结算后暴露）
- v-model on type=number 自动转 number：DeskView 校验已字符串化（jsdom 测试抓出的真实 bug）
- 管理端 dev 需 `ADMIN_TOKEN=dev-admin-token` 起 uvicorn（前端默认发该头）；截图证据 qa/admin-desk/

## [0.3.0-orders] - 2026-12-02

### 功能
- 小程序下单链路闭环：卖废品页（选品类/估重或数量 → 上门收/送到站 → 时段+地址 → 提交）、我的订单（按状态分组、取消）、订单详情（进度时间线、明细、预估合计、取消）
- 订单 API：`POST /api/orders`（创建即快照价格）、`GET /api/orders/mine`、`GET /api/orders/{id}`、`POST /api/orders/{id}/cancel`
- 小程序用户身份：X-Openid 请求头，首次访问自动建档（User get-or-create）；无 openid 一律 401
- 价格快照：下单时把当时价目写进订单行（unit_price + 预估金额），跨日改价不影响已下订单；无当日价目回退最近历史价目
- 单号格式 `R{yyyymmdd}-{id:04d}`；预估金额 = Σ(单价×数量) 两位小数
- `miniprogram/utils/order-form.js`（勾选/估重/合计/涨跌速览）与 `order-view.js`（状态文案/摘要/分组/时间）纯函数，node 断言覆盖
- request.js 非 2xx 统一 reject `{statusCode, data}`，页面直接透出服务端 422 文案
- 验收脚本 `scripts/verify-orders.sh`（下单→我的→详情→取消→401/404 回环 + 三端测试套件）；UI 治理 U1 证据 qa/orders-flow/（impl/proto 并排截图 + visual-qa + accessibility）
- 终审加固（对抗审查修复轮）：小程序启动即生成并持久化**每装机唯一**的 mock 身份（原 login() 无调用方，新装机 401）；预估金额与服务端行级 half-up 舍入对齐，提交前本地校验（按件必须整数、估重两位小数）；行金额超 Numeric(10,2) 返回 422 而非 500；取消改条件更新（与未来接单并发安全）；首访建档随读请求落库（原每请求重复 INSERT）；空白地址/时段 422；已取消订单详情不再显示"待称重结算"，列表金额一律标"预估"不冒充实付

### 设计原理
- 先校验后落库：所有订单行校验通过才创建 Order，失败请求不留半截数据（Test 抓出 Order 计数泄漏后重构）
- 归属校验返回 404 而非 403：不暴露他人订单是否存在
- 取消幂等：已取消重复取消返回 200；已接单/已完成 409
- 称重日价规则贯穿文案：页面一律标"以实际称重日价为准"，预估≠结算
- 原型裁定差异（计划内已批）：地址簿单选→手输一行（地址簿属"我的"模块）；导航前往→复制地址（无坐标）；无手写便签；结算区只显示"待站长称重结算"（无结算数据不伪造）；已取消订单按原型从列表隐藏

### 注意事项
- 订单状态机 pending→accepted→done/cancelled；accepted/done 由管理端订单看板切片实现（下单链路只产生 pending）
- 时段/站点信息为 config.js 客户端常量（SLOTS/SITE），暂无后端配置
- sell 页单位计价数量 Math.floor 后传整数，0.5 之类的输入会变 0 被服务端 422 拦下（提示文案由 422 detail 透出）
- 小程序截图证据由 qa/orders-flow/build-previews.mjs 托架生成（真实 API+真实 wxss+真实 utils），运行时逻辑由 node 断言覆盖

## [0.2.1-prototype-fidelity] - 2026-12-02

### 功能
- 管理端价目表页与小程序首页按 dir-1 高保真原型重写（用户指令：页面必须按原型实现）
- 价目 API 扩展：`prev_price`（昨日价，today/categories 均带）、`published`+`date`、`GET /changes` 不带 category_id 返回全品类最近 100 条（带品类名）、`POST /api/prices/today/publish`（物化今日价目，幂等，发布不写调价记录）
- 管理端：报头式价目头（标题+日期+徽记+双细线）、发布行、分组细线表（今日价/昨日价/涨跌·较昨日）、行内调价弹窗（衬线大数字输入）、底部全局调价记录；侧边栏外壳按原型（青山回收/站长端+绿线选中）
- 小程序首页：hero 照片（提取自原型 base64 → assets/hero.jpg）、标语、节头徽记（今日已更新/沿用昨日价目）、大类 tabs、衬线绿价+▲▼较昨日、底部 上门收/送到站/问一问 固定操作区
- 价目输出按大类 sort 排序（今日价目与 categories 一致）；种子大类顺序对齐原型（纸类/塑料/金属/家电/其他），upsert 同步 sort

### 设计原理
- 原型即验收标准：逐区块对照原型源文件实现，Playwright 截图并排核对（qa/prices-rework/）
- 有意差异：徽记"示例价目"→真实发布状态；手写便签（示例文案）不实现；弹窗去掉"生效日期"（后端仅当日生效，保留会造假）
- 交互从"行内编辑+整表保存"改为原型模型"行级调价弹窗即时生效"，竞态防护保留（saving 锁+禁用态）

### 注意事项
- 小程序截图证据由 qa/prices-rework/build-mp-preview.mjs 托架生成（真实 API+真实 wxss），运行时逻辑由 node 断言覆盖；真机视觉以微信开发者工具为准
- mp 上门收/送到站带 mode 参数跳转 sell 页，sell 页尚未消费该参数（下单链路任务处理）

## [0.2.0-prices] - 2026-12-02

### 功能
- 第一条真实业务链路：价目表
- `GET /api/prices/today`：当日价目，无当日价目回退最近一份历史价目，空库返回空列表；金额 JSON 序列化为字符串保两位小数
- 管理端调价 API：`GET /api/prices/categories`（全品类含未定价）、`PUT /api/prices/today`（upsert 当天价目）、`GET /api/prices/changes`（调价记录）
- 新表 `price_change_logs`（时间+旧值+新值，spec 对账要求）：只有价格实际变化才写记录，同价重复提交幂等
- 管理端价目表页：16 品类分 5 大类表格、行内调价、保存只提交改动行、每行调价记录抽屉（UI 治理 U1，证据见 docs/design/qa/prices-admin-u1/）
- 小程序首页：今日价目分大类卡片 + 卖废品/问价助手入口 + 空态文案
- 品类种子脚本 `server/scripts/seed_categories.py`（幂等；`--with-demo-prices` 写示例价）
- 可复用验收脚本 `scripts/verify-prices.sh`（数据库→迁移→种子→API 调价回环→管理端代理→三套件）

### 设计原理
- 调价只写当天价目，直接生效（spec：站长调价即时生效）；未来生效日排期 V1 从简不做
- 测试用"单事务 + 依赖覆盖 + 回滚"模式，绝不污染开发库（吸取骨架期 drop_all 删表教训）

### 注意事项
- 品类集为常见默认值，写在 `seed_categories.py` 顶部，后续"设置"模块再做品类管理界面
- UI 视觉基线已落 `docs/design/UI_VISUAL_BASELINE.json`（dir-1 留白信任，2026-11-25 批准）

## [0.1.0-skeleton] - 2026-11-26

### 功能
- 四端骨架落地：server（FastAPI + SQLAlchemy 2 + Alembic）、admin（Vue3 + Vite + Element Plus）、miniprogram（微信原生 6 页）、agent 模块（OpenAI 兼容客户端封装 + 2 条工具定义）
- 数据模型：设计文档 §6 全部 10 张表（users / categories / price_lists / price_items / orders / order_items / settlements / inventory_flows / agent_sessions / agent_messages），金额一律 Numeric(10,2)
- API 占位：/api/prices/today、/api/orders（GET+POST）、/api/settlements、/api/agent/chat 统一 501 `{"detail":"not implemented"}`
- 管理端 5 路由占位（/orders /desk /prices /ledger /settings）+ 设计 token CSS（松绿 #2F5D3A / 冷纸白 #FAFAF7）
- 小程序：3 项 tabBar（selectedColor #2F5D3A）、mock 登录（MOCK_LOGIN 开关）、X-Openid 请求封装

### 设计原理
- 骨架阶段零业务逻辑：路由全部 501，模型只做结构正确性测试（Decimal 两位小数往返、散客订单 user_id 可空）
- 小程序 utils 用 CommonJS，保证 Node 可直接 require 单测
- order_no 骨架阶段可空，业务任务再补单号生成规则

### 注意事项
- 本地开发禁止起 Docker：PostgreSQL 用本机 pg_ctl 起（C:\Work\application\PostgreSQL\16），waste/waste 连 waste_recycling
- 首迁移 revision `2e529e709599`，`alembic upgrade head` 已应用
- 小程序为 touristappid 占位，真实 appid 与微信登录属资质事务，开发阶段不处理
