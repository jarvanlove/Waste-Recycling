# Testing

## Commands

后端（`server/`，venv 已装依赖）：

```bash
cd server
./.venv/Scripts/python.exe -m pytest -q            # 单元/接口测试（当前 217 例；agent LLM 用例 Fake 注入零触网）
./.venv/Scripts/alembic.exe current                # 必须是 (head)
# 迁移改动强制往返验证：先 downgrade -1 再 upgrade head（deploy 前必跑）
./.venv/Scripts/python.exe scripts/seed_categories.py --with-demo-prices
# Agent LLM 冒烟（可选，需 .env 配好 MINIMAX_API_KEY / DEEPSEEK_API_KEY）：小程序问一问发「旧空调多少钱」，
# 期望 LLM 口语化回复 + 按件卡片照常出现；未配置/调用失败时静默走规则引擎（无需额外验证）
```

管理端（`admin/`）：

```bash
cd admin
npm test          # vitest（当前 78 例）
npm run build     # 生产构建（chunk 大小警告为既有项）
```

全链路验收（Git Bash，前置：PG 在线；自起 8010 不碰开发口 8000；对累积库幂等可重复跑）：

```bash
bash scripts/verify-orders.sh                    # 尾行 ORDERS SLICE VERIFICATION PASSED 即通过
VERIFY_LLM_LIVE=1 bash scripts/verify-orders.sh  # 可选：追加 8012 真微信 code 422 + MiniMax/DeepSeek 官方模型列表实弹（耗 token）
```

`verify-orders.sh` 主入口仅持有全局环境钉值、四字段 `restore_llm()` 与统一 `cleanup()` EXIT trap；业务断言按域纯搬迁至 `scripts/verify/{00-infra,10-orders,20-ledger-inventory,30-outbound-idempotency,40-addresses-session,50-agent-llm,60-site-categories,70-test-suites,90-llm-live}.sh`（顶层 `source` 共享变量，测试段显式重置 cwd）。

工程化自检（0.19.0）：

```bash
bash scripts/review.sh --intent "<切片目标>" --jobs 1 --timeout 1200   # codex 三镜只读审查，末行 REVIEW COMPLETED，产物在 .reviews/<ts>/（自动排除小程序密钥配置/.env*/*.dump*）
pwsh -NoProfile -File scripts/db/backup-postgres.ps1 -BackupDir "D:\backup" -WhatIf   # 备份预演（不执行 dump、不删旧档）
```

数据库索引基准（0.20.0，仓库根目录执行；只建删 `waste_recycling_bench_<pid>` 临时库，不动开发库）：

```bash
server/.venv/Scripts/python.exe scripts/db/bench-indexes.py   # 29 万行合成数据，16 条热查询 EXPLAIN (ANALYZE, BUFFERS) 前后对比 → .reviews/index-bench/<ts>/report.md
```

新增索引改动时同步核对 `server/tests/test_indexes.py`（模型 metadata ↔ 迁移 `INDEXES` ↔ 开发库 `inspect` 三方一致，且品类+方向倒序查询无顶层 `Sort`）；禁止对存在既有漂移的模型直接跑 `--autogenerate`。

小程序纯函数/页面桩脚本（项目根目录 node 直跑）：

```bash
node miniprogram/scripts/check-structure.mjs   # 骨架结构
node miniprogram/scripts/test-auth.mjs         # 登录
node miniprogram/scripts/test-group-prices.mjs # 价目分组
node miniprogram/scripts/test-home-seq.mjs     # 首页请求时序
node miniprogram/scripts/test-order-form.mjs   # 下单纯函数
node miniprogram/scripts/test-order-view.mjs   # 订单视图纯函数
node miniprogram/scripts/test-mine-view.mjs    # 我的页纯函数
node miniprogram/scripts/test-mine-page.mjs    # 我的页桩（并发/stale guard）
node miniprogram/scripts/test-ask-page.mjs     # 问一问桩
node miniprogram/scripts/test-sell-address.mjs # 下单地址调和
node miniprogram/scripts/test-sell-prefill.mjs # 问一问卡片预填下单
node miniprogram/scripts/test-site.mjs         # 站点信息回退
```

UI 治理（U1+ 页面改动时）：`otw.py ui init/record-evidence/check`，证据放 `qa/<task>/` + `docs/design/qa/<id>.md`，原型对照截图必附。

## Minimum Verification Matrix

| Change type | Required checks |
|---|---|
| Documentation/config only | Read-through and affected-link check |
| UI/frontend | `npm test` + `npm run build` + Playwright 截图对照原型（U1 走 otw check） |
| Backend/domain/API | `pytest -q` 相关文件 + verify-orders.sh 一轮 |
| Database/auth/security/deployment | 迁移往返 + 上表全量 + 手动 smoke（按 DEPLOYMENT/OPERATIONS 步骤） |

## Completion Rule

Report exact commands run. If commands are TODO or cannot run locally, state the blocker and the remaining risk.

## When To Update This File

Update this file when:

- Verification commands change.
- A new test class, smoke path, or manual check becomes required.
- A bug fix adds a regression path that future agents must keep running.
