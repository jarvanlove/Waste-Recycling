# Tasks

## Now

- None（0.20.0 已交付，下一刀从 Next 立项）

## Next

V2 候选（仅记录，启动前先立项进 plan）：

- 真实微信登录替换 MOCK 开关（资质事务用户自行办理）
- 小程序下单页按 category_id 选品重构（CHANGELOG 0.9.0 接受项）

## Blocked

- None.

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
