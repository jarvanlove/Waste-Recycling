# Product Spec

## Product

- Name: Waste-Recycling（仓笑 · 废品回收站数字化系统）
- Project slug: `waste-recycling`
- Target users: 站长（家庭自营废品回收站，不请员工、家里人经营）+ 周边居民（微信小程序用户）
- Core problem: 家庭站靠口头的报价、手写的记账管不住「上门/到店并行」的生意——价格一天一变、订单靠微信聊天翻、称重结算易错账、库存心里没数
- Promise: 一部手机管报价和下单，一块屏幕管接单、称重、结算、记账、库存——当天上手，不增加雇人成本

## Current Scope

Must have（V1，已全部落地，2026-12-08）：

- 价目表：按大类分组的每日价目（按重/按件），默认沿用最近价目，管理员在「今日价目」行内批量改价、底部「保存全部修改」一次提交即全员生效（无「发布」动作），支持「按昨日价填入」草稿与「当前执行 M月D日 价目」徽记
- 下单：居民小程序两步选品与确认预约（品类估重/按件数量、真实未来日期时段、地址簿/粘贴拆地址与 11 位手机号、备注），支持上门收或送到站两种方式，提交即得 6 位核销码
- 订单看板：管理员接单/取消（明示取消不发微信通知），卡片展示电话一键复制/`tel:` 拨打、备注、核销码与逾期置顶；支持自绘弹窗改期（日期+三档 listbox）与「历史订单」tab（状态/关键字/起止日期/分页/详情展开/带鉴权 CSV 导出）
- 称重结算台：上门单按实际称重结算（可手改单价、±0.5/±1 步进、无原生 spinner），到店散客直接开单（微信/现金）；抹零快捷 chips（覆盖填入）+ 手填优惠 + 议价说明留痕（`discount_amount`/`remark`），回执「已付款给居民」展示原价/抹零/实付；支持台内关联待办单自绘下拉与手机专用单流布局+明细抽屉
- 流水账：收货支出与卖货收入并列，卖货登记、今日/本周汇总；日期区间/收支类型筛选、分页查询与 CSV 导出
- 库存：结算自动写入库流水，按大类聚合结余；出入库流水双向查询，支持按品类/方向筛选与分页
- 基础设置：品类管理（增删改、计价方式、按件单位 `unit` 自绘 listbox 台/个/件/只/捆或自填 ≤4 字、引用守卫删除置灰提示）+ 站点信息（名称/营业时间/地址/电话，填后可一键拨打提示，小程序实时生效）
- Agent 问一问：报价问答（品类识别/多品类并列/按件草稿卡片预填下单）、结构化订单卡查单跳详情、域外回复快捷去下单

Explicitly not doing unless added to `TASKS.md`:

- 微信资质申请（AppID/备案/订阅模板申请由用户线下办理，代码侧已支持真实 code2session 与 mock 双模）
- 最低上门起送门槛、会员积分体系、派单优化、拍照识图估价（V2/V3 候选）
- 微信支付的线上收付（V1 结算为线下转账/现金记账）

## Core User Flows

### Flow 1：居民卖废品（小程序）

- Entry: 微信打开小程序「价目」页或「问一问」
- Steps: 看今日价/问 AI 报价 → 选品类估重（或点草稿卡片预填）→ 选上门未来时段+地址与手机号（或选送到站）→ 提交订单并生成 6 位核销码 → 等站长接单 → 师傅上门/到店交投核对手机/核销码 → 站长称重结算（可抹零/熟人赊账）→ 小程序「我的」看结算记录与金额
- Success: 订单状态流转 pending → accepted → done，结算金额按称重当日价目、结算记录可回溯
- Failure states: 手机号缺失/格式错、地址缺失、时段已过或服务端 422 在页面顶部常驻错误 banner + 字段红框红字 + 底栏摘要持久展示并自动滚至可见处（不只弹 toast）；登录失败页面内常驻中文错误卡与「重新登录」；价目加载失败有重试；pending 订单可二次确认后取消；问一问域外问题给出去上门收/送到站快捷按钮

### Flow 2：站长经营（管理端）

- Entry: 浏览器打开管理端 → 未登录自动跳 `/login` 输入站长密码登录（`ADMIN_PASSWORD`，回退 `ADMIN_TOKEN`）→ 跳回目标页；关闭标签页或「退出登录」二次确认后需重新输入密码
- Steps: 订单看板/历史查询接单、改期或去称重结算 → 称重结算台核对客户信息、称重抹零并「确认付款」 → 今日价目页行内批量改价「保存全部修改」（小程序立即生效） → 流水账登记卖货/导出 CSV、库存看结余 → 设置页改品类/单位/站点电话与问一问引擎
- Success: 结算即记账即入库，三账同源（流水/库存/结算记录一致）；价目保存即生效；手机 390px 与电脑桌面均可顺畅完成核心作业（无横向溢出、无原生控件外观）
- Failure states: 密码错误 401 常驻「密码错误，请重新输入」；会话过期 401 自动清态回登录页；`SESSION_SECRET` 缺失 503 明确提示；删除被引用品类按钮置灰并 `title` 说明原因；称重提交结果未明锁单只允许原样重试或再开一单，关联订单预载失败禁止结算

## Acceptance Criteria

- Every non-trivial task is represented in `TASKS.md`.
- Scope changes update this file before implementation.
- Implementation work follows `ARCHITECTURE.md` and is verified through `TESTING.md`.

## When To Update This File

Update this file when:

- A user-facing requirement changes.
- MVP scope, non-goals, target users, or acceptance criteria change.
- A task requires behavior not already covered by this spec.

Do not update this file for routine implementation details, refactors, or bug fixes that do not change product behavior.

## Change Log

| Date | Change | Reason | Impact |
|---|---|---|---|
| 2026-11-26 | Project control files initialized | Attach project to ObsidianToWiki AI workflow | Documentation/control-plane only |
| 2026-12-08 | V1 范围与双主流程填实 | V1 五模块落地后固化 spec，明确 V2 非目标 | 文档对齐现状，无行为变更 |
| 2026-12-08 | 出库减库存 + 结算幂等键移出非目标 | 0.11.0 回填两项 V2 接受项（卖货挂品类即出库、结算幂等键重放） | 库存净结余语义；重试安全 |
| 2026-12-11 | 台账筛选/分页/CSV 导出 + 库存流水筛选分页 + 称重台快捷修正 | 0.18.0 补齐日常经营查账、追溯出库与连续称重效率 | 零 schema 变更；汇总下推 SQL |
| 2026-12-21 | 品牌统一「仓笑」并清理开发库测试残留 | 微信过审名与站内品牌一致；验收/测试改用一次性隔离库 | 保留真实用户待接单与 4 条非测试卖货记录；无 schema 变更 |
| 2026-12-23 | 0.22.0 后端地基：手机号/真实时段/核销码、抹零/赊账字段、历史查询、密码登录 API | 12 项业务场景后端先行，不碰未获批 UI | 上门单需手机号且时段未过；新表迁移 `b7c2d8e4f901` |
| 2026-12-23 | 0.23.0 小程序按批准 polish-v1 Golden 落地 UI/交互（含两步下单、核销码/抹零/电子结算单图片、问一问查单卡、我的资料与地址、登录错误常驻卡） | 用户批准设计稿后落地视觉与居民端体验闭环；欠款卡与订阅按钮留刀 5 | 原生 tabBar/导航保留；欠款与订阅授权延至 0.25.0 |
