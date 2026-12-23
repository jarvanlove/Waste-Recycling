# Tasks

## Now

- 刀 3（0.23.0）小程序已按用户批准的 `design-demos/polish-v1/` Golden 完成 UI 与交互落地（见下方 Done）。下一切片：刀 4（0.24.0）管理端按 Golden 落地。

## 0.21.0 收口记录

- 0.21.0 数据止血与品牌统一：verify/pytest 一次性临时库隔离；物理备份后经 dry-run 用户确认清洗开发库（订单 293→1、结算 190→0、卖货 122→4、流水 207→0、用户 12→1）；品牌统一「仓笑」。第十八轮三镜 REJECT 的 9 项去重问题全部修复：发布后首次打开/复核失败立即经统一 `Move-BackupToQuarantine` 隔离坏档不占 `Keep` 配额且不删旧档（新场景 `post-publish-pre-open-corrupt` Keep=2 跨轮验证 A+C）；`stop_owned_psql` 用 `GetProcessById` 持有句柄核 `StartTime` Ticks 后 `$proc.Kill()`（实战拦截 PID 20752 被 WeChatAppEx 复用误杀），`tasklist` 核 `psql.exe` 映像名；未确认进程树/本人 psql 未杀净登记 `_drop_forbidden_reasons` 拒绝 FORCE DROP；建库后立即注册 atexit、正常结束（含单场景）显式验证删库成功后才退出 0；修复 `observer-endpoint.py` NameError 并实跑通过；非取消白名单场景 `script_leftovers` 非空在测试兜底前直接判失败；篡改注入只捕 `WriteAllBytes` 的 `IOException` 并核旧档 `previous_hash` 与新增路径归属；预检与 `stop_pid` 统一 `timeout --kill-after=2s 10s` 并严核 `ps -W -p` 行；并发脚本删除宽泛 `pg_cancel_backend` 改被动等待后端退出。全量 pytest 244 passed，`bash -a` 与普通完整 verify 两轮 `full-baseline=matched` PASSED，双 PowerShell 17 场景 × 2 = 34 组故障 + 三项变异自检 + 双宿主 `-WhatIf` 单次 RC=0，安全/边界单测、observer 端点、并发、JUnit 28 项、admin build、真实备份 `round18-final`（43,315B，`pg_restore --list` 143 行）全过，开发库业务数据不变、`temp_dbs=0`；第十九轮三镜 REJECT 的 9 项去重问题亦已全部修复（`.quarantine-pending` 持久标记跨轮防挤旧档、psql `OpenProcess` 内核句柄 + `GetProcessTimes` 同源 Ticks + `psql:` 默认禁删白名单回执、`run_injected` Job Object + 启动闸 + `run:` 默认禁删统一全部备份子进程、pytest 去裸 PID taskkill、`instance_key` 创建实例冻结绑定与临界区 `_require_no_other_backends`、`stop_pid` `WINPID` 表头校验与计数哨兵变异对照、第 18 场景跨轮真实独占锁与第 4 项变异；并根除 `pre-freeze-corrupt` 中点假绿、`re.sub` 未锚定、基线缺失假绿三处测试缺陷），实测 pytest 244 passed、两轮 verify `full-baseline=matched`、36 组故障+四项变异+双宿主 WhatIf RC=0、vitest 79、admin build、`round19-final` 备份全过、临时库零残留；第二十轮复审按用户决定不再追跑（第十九轮修复尚未经 Codex 复审确认无 high/medium，剩余风险已记录于 `.reviews/0.21.0-round19/lead-judgment.md`）。

## Next

- 0.24.0（刀 4）：管理端密码登录页与退出守卫、移除 `VITE_ADMIN_TOKEN`、订单看板改期弹窗/历史查询（含 `GET /api/admin/orders/export.csv` 导出接口与 `BoardOrderOut.method` 字段补齐）、称重台抹零（快捷钮覆盖填入语义）、价目改即存与手机适配；侧栏欠款角标统一为「当前欠款客户数」。
- 0.25.0（刀 5）：赊账还款与台账口径、混装一口价收购与拆包、80mm 小票与电子结算单图片、微信订阅消息发送。

## Blocked

- （无）高保真设计稿已于 2026-12-23 获用户批准（「设计稿通过，开始刀 3」），刀 3 已完成，刀 4/刀 5 按批准稿推进。

## Done

- 2026-12-23: 0.23.0 小程序按批准 polish-v1 Golden 落地 UI 与交互（7 页面四件套重写、原生 tabBar PNG、两步下单与结构化日期时段/手机号强校验/粘贴拆地址/常驻三处错误提示、问一问 order_card 查单卡与域外快捷按钮、订单状态筛选与取消单展示、详情 6 格核销码/真实时间轴/抹零明细/电子结算单 canvas 保存相册、我的资料与地址分字段读写及退出登录、登录页真实错误常驻卡；Agent 增 `out_of_domain`；新增长期托架 `qa/mp-harness/`；pytest 259 passed、22 个 mjs + check-structure、vitest 79、admin build、隔离 verify 全过，5 个 U1 `ui check --phase close` 全部 passed=True；按用户铁令未执行任何 review/Codex 复审）
- 2026-12-23: 0.22.0 后端数据模型与核心接口地基 + 管理端密码登录 API（迁移 `b7c2d8e4f901`、双通道 `require_admin`、上门强制手机号与真实时段、6 位核销码、状态时间戳、历史查询分页、抹零与赊账 debit 挂账、品类单位、地址拆分与用户资料；pytest 258 passed、连续两轮隔离 verify PASSED）
- 2026-11-26: Initialized project-level AI control files.
- 2026-12-02 → 2026-12-08: V1 实现冲刺——价目 0.2.0 / 订单 0.3.0 / 看板结算 0.4.0 / 流水 0.5.0 / 我的地址 0.6.0 / 问一问 0.7.0 / 库存 0.8.0 / 设置 0.9.0（每切片含对抗审查修复轮）
- 2026-12-08: V1 收尾 0.9.1-ops——DEPLOYMENT/OPERATIONS/TESTING 写实、PRODUCT_SPEC 填实、wiki file-back
- 2026-12-11: 0.18.0 管理端经营完善——台账筛选/分页/CSV 导出 + 库存流水筛选/分页 + 称重台搜索/回车入行/明细回填 + 汇总下推 SQL（U1，codex ×3 修复轮 12 落地 / 4 驳回）
- 2026-12-11: 0.19.0 工程化三项——`scripts/review.sh` codex 三镜审查脚本化（敏感文件排除/超时/串并行）+ `verify-orders.sh` 模块化（统一 EXIT cleanup）+ `scripts/db/backup-postgres.ps1` 原子备份与任务计划程序模板
- 2026-12-14: 0.20.0 数据库索引性能——7 个热查询复合索引（手写迁移 `e6f7a8b9c0d1`）+ 隔离临时库 PG16 `EXPLAIN (ANALYZE, BUFFERS)` 前后基准 + 索引计划回归测试（5 例）

## When To Update This File

Update this file when:

- A task starts, changes scope, becomes blocked, or is completed.
- Verification leaves residual risk or follow-up work.
- User feedback becomes a bug, requirement, documentation task, or release task.

Keep task rows concise. Put detailed analysis in `docs/ai-workflows/`, an ADR, or the project wiki when it has long-term value.
