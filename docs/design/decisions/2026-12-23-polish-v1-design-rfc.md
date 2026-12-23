# Design RFC：仓笑 polish-v1 双端视觉精修与 12 场景界面语言

- 日期：2026-12-23
- 状态：**Approved（已批准）**——用户于 2026-12-23 第 5 轮修稿后明确拍板「设计稿通过，开始刀 3」，登记于 `design-demos/direction-approved.md`。自 0.23.0（刀 3 小程序）起按本 RFC 与 `design-demos/polish-v1/` Approved Golden 落地 UI 实现；`UI_VISUAL_BASELINE.json` 保持 dir-1 不动。
- 视觉方向：dir-1 留白信任的 **3A 深度精修**（保留项目 baseline `dir-1 留白信任` 与 `UI_VISUAL_BASELINE.json` 纸感基因，属 U2 精修而非另起 U3 方向）。
- 对应规范细节：`design-demos/polish-v1/brand-spec.md`、打磨证据 `design-demos/polish-v1/polish-log.md`、方向记录 `design-demos/direction-approved.md`。

## 1. 目标与范围

把用户在双端体检后拍板的 12 个业务场景一次性落成一套统一的双端视觉与交互语言，覆盖：
- 小程序 10 屏（375×812）：首页价格首屏、卖废品选品、预约联系、醒目校验报错、问一问、订单列表、订单详情待上门/已完成（抹零留痕 + 电子结算单图片）、我的（欠款/电话/地址/退出）、登录页。
- 管理端桌面 12 屏（1440×900）：密码登录页、满宽订单看板、改期自绘弹窗、历史订单全量查询、称重结算台（按品类 / 混装一口价两种模式）、今日价目批量即改、欠款管理、库存混装拆包抽屉、结算回执 + 80mm 小票、流水账（赊账/还款口径分离）、设置（单位自绘 listbox + 按钮统一规格）。
- 管理端手机 3 屏（390×844）：单列订单看板、专用手机称重布局、卡片式今日价目改价。

## 2. 核心设计决策

### 2.1 圆角梯度语义 token（新增）
在既有纸白/松绿/墨色 token 基础上扩展圆角与阴影梯度（管理端写入 `admin/src/styles/tokens.css` 语义变量，小程序写入 `app.wxss` 的 rpx 对应值）：

| 语义 token | CSS px（管理端） | 小程序建议（rpx） | 用途 |
|---|---|---|---|
| `--r-xs` | 6px | 12rpx | 徽标、小内嵌块 |
| `--r-sm` | 10px | 20rpx | 输入框、次按钮、小胶囊外框 |
| `--r-md` | 14px | 28rpx | 标准卡片 |
| `--r-lg` | 20px | 40rpx | 重点大卡、弹窗 |
| `--r-pill` | 999px | 999rpx | 分类胶囊、搜索框、开关 |
| 气泡圆角 | 18px + 发送角 4px | 36rpx + 8rpx | 问一问对话气泡不对称圆角 |
| 打印件圆角 | 0–4px | 0–8rpx | 电子结算单、80mm 小票（打印纸语言） |

主按钮采用松绿微梯度 `linear-gradient(165deg,#396f47 0%,#285332 100%)` 与浅松绿投影（均为既有 `--pine #2F5D3A` 同色相推导），不引入新色相。

### 2.2 字阶与衬线使用边界
- 正文 ≥14px（小程序 ≥28rpx），标签 ≥12px（小程序 ≥24rpx），对比度 ≥4.5:1；本套设计稿已用 `design_lint.py check` 实测 0 红灯（含 10px/11px 小字清零、取消单去 `opacity` 降透明改显式色值）。
- 衬线（Noto Serif SC / Georgia）**只给金额数字与品牌登录字**；常规标题/正文用黑体。

### 2.3 纯手写内联 SVG 图标（不引第三方图标库）
- 延续 `UI_CONTRACT.md`「禁第三方图标库（除非 Design RFC 批准）」：**本 RFC 不批准引入任何图标库或 UI 库**，全部使用项目自维护的手写 SVG `<path>` 组件（原型见 `ui.js` `ICONS`）。
- 小程序原生 tabBar 因平台限制不支持 SVG：由构建/脚本预生成 81×81px PNG 存入 `miniprogram/assets/tabbar/` 并提交 git（普通态灰、选中态松绿），「问一问」在首页做醒目卡片入口，不占底部 tab 名额。

### 2.4 自绘控件铁律延续与价格/结算语义
- 管理端 0 原生 `<select>`、0 原生 number spinner（`inputmode="decimal"` 文本输入 + 正则校验 + 自绘步进按钮）、radio/switch/listbox 全部自绘且键盘可达（方向键/Enter/Esc、focus-visible）。
- 业务界面语义：
  - 价目页取消「发布」按钮，改「行内改价 → 变更行高亮 → 保存全部修改（N）」，保存即对居民生效。
  - 称重结算主按钮统一为「确认付款」，入账成功回执为「已付款给居民」；议价/抹零显示原价、优惠、实付与留痕说明。
  - 混装一口价用「总重 + 一口价金额」两大输入，参考均价仅展示不反算单价，避免舍入误差。
  - 订单详情与看板卡片固定展示 6 位核销码、手机号大字与复制/拨打、真实时间戳时间轴。

## 3. 与既有基线的关系
- 项目方向 baseline 仍为 **dir-1 留白信任**；本稿是 dir-1 的精修 Golden 候选，不新增 U3 方向。
- 用户在对话中明确回复确认本套高保真稿后，才把本文件状态改为 Approved，并更新 `UI_CONTRACT.md` 候选记录为正式 Approved Golden、同步各模块 `docs/design/ui-tasks/*.yaml` 的对照 Golden 路径（按 U1/U2 切片进入刀 3/刀 4/刀 5 实现）。

## 4. 验收证据（设计阶段）
- 25 屏原尺寸 PNG：`design-demos/polish-v1/shots/final/`；改前改后对比 `compare.html`；总览 `index.html`。
- `design_lint.py check`：`mp.html`、`admin.html` 均「没有红灯，也没有模板装饰」。
- `shot.py final`：25 屏 0 溢出、0 未插值源码残留。
