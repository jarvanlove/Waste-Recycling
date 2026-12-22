# Tasks

## Now

- 0.21.0 数据止血与品牌统一：verify/pytest 一次性临时库隔离；物理备份后经 dry-run 用户确认清洗开发库（订单 293→1、结算 190→0、卖货 122→4、流水 207→0、用户 12→1）；品牌统一「仓笑」。第十八轮三镜 REJECT 的 9 项去重问题全部修复：发布后首次打开/复核失败立即经统一 `Move-BackupToQuarantine` 隔离坏档不占 `Keep` 配额且不删旧档（新场景 `post-publish-pre-open-corrupt` Keep=2 跨轮验证 A+C）；`stop_owned_psql` 用 `GetProcessById` 持有句柄核 `StartTime` Ticks 后 `$proc.Kill()`（实战拦截 PID 20752 被 WeChatAppEx 复用误杀），`tasklist` 核 `psql.exe` 映像名；未确认进程树/本人 psql 未杀净登记 `_drop_forbidden_reasons` 拒绝 FORCE DROP；建库后立即注册 atexit、正常结束（含单场景）显式验证删库成功后才退出 0；修复 `observer-endpoint.py` NameError 并实跑通过；非取消白名单场景 `script_leftovers` 非空在测试兜底前直接判失败；篡改注入只捕 `WriteAllBytes` 的 `IOException` 并核旧档 `previous_hash` 与新增路径归属；预检与 `stop_pid` 统一 `timeout --kill-after=2s 10s` 并严核 `ps -W -p` 行；并发脚本删除宽泛 `pg_cancel_backend` 改被动等待后端退出。全量 pytest 244 passed，`bash -a` 与普通完整 verify 两轮 `full-baseline=matched` PASSED，双 PowerShell 17 场景 × 2 = 34 组故障 + 三项变异自检 + 双宿主 `-WhatIf` 单次 RC=0，安全/边界单测、observer 端点、并发、JUnit 28 项、admin build、真实备份 `round18-final`（43,315B，`pg_restore --list` 143 行）全过，开发库业务数据不变、`temp_dbs=0`；第十九轮三镜 REJECT 的 9 项去重问题亦已全部修复（`.quarantine-pending` 持久标记跨轮防挤旧档、psql `OpenProcess` 内核句柄 + `GetProcessTimes` 同源 Ticks + `psql:` 默认禁删白名单回执、`run_injected` Job Object + 启动闸 + `run:` 默认禁删统一全部备份子进程、pytest 去裸 PID taskkill、`instance_key` 创建实例冻结绑定与临界区 `_require_no_other_backends`、`stop_pid` `WINPID` 表头校验与计数哨兵变异对照、第 18 场景跨轮真实独占锁与第 4 项变异；并根除 `pre-freeze-corrupt` 中点假绿、`re.sub` 未锚定、基线缺失假绿三处测试缺陷），实测 pytest 244 passed、两轮 verify `full-baseline=matched`、36 组故障+四项变异+双宿主 WhatIf RC=0、vitest 79、admin build、`round19-final` 备份全过、临时库零残留；第二十轮复审按用户决定不再追跑（第十九轮修复尚未经 Codex 复审确认无 high/medium，剩余风险已记录于 `.reviews/0.21.0-round19/lead-judgment.md`）。

## Next

- 设计线：0.21.0 闭环后按已选 dir-1 纸感方向制作双端高保真精修稿，覆盖 12 项经营场景并交用户确认。
- 0.22.0：后端数据模型与核心接口地基、管理端密码登录 API。
- 0.23.0–0.25.0：小程序 UI、管理端 UI、赊账/混装/小票/订阅消息闭环（严格按批准计划）。

## Blocked

- 刀 3/刀 4 的产品 UI 实现：等待用户明确确认高保真设计稿。

## Done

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
