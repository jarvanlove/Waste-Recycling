# Tasks

## Now

无（V1 收尾完成，2026-12-08）

## Next

V2 候选（仅记录，启动前先立项进 plan）：

- Agent 接真实 LLM（client.py 已留位，规则引擎兜底语义不变）
- 库存出库（direction=out 已留口）+ 结算重试幂等键（CHANGELOG 0.9.0 接受项）
- 真实微信登录替换 MOCK 开关（资质事务用户自行办理）
- 小程序下单页按 category_id 选品重构（CHANGELOG 0.9.0 接受项）

## Blocked

- None.

## Done

- 2026-11-26: Initialized project-level AI control files.
- 2026-12-02 → 2026-12-08: V1 实现冲刺——价目 0.2.0 / 订单 0.3.0 / 看板结算 0.4.0 / 流水 0.5.0 / 我的地址 0.6.0 / 问一问 0.7.0 / 库存 0.8.0 / 设置 0.9.0（每切片含对抗审查修复轮）
- 2026-12-08: V1 收尾 0.9.1-ops——DEPLOYMENT/OPERATIONS/TESTING 写实、PRODUCT_SPEC 填实、wiki file-back

## When To Update This File

Update this file when:

- A task starts, changes scope, becomes blocked, or is completed.
- Verification leaves residual risk or follow-up work.
- User feedback becomes a bug, requirement, documentation task, or release task.

Keep task rows concise. Put detailed analysis in `docs/ai-workflows/`, an ADR, or the project wiki when it has long-term value.
