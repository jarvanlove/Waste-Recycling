# Testing

## Commands

后端（`server/`，venv 已装依赖）：

```bash
cd server
./.venv/Scripts/python.exe -m pytest -q            # 单元/接口测试（当前 129 例；agent LLM 用例 Fake 注入零触网）
./.venv/Scripts/alembic.exe current                # 必须是 (head)
# 迁移改动强制往返验证：先 downgrade -1 再 upgrade head（deploy 前必跑）
./.venv/Scripts/python.exe scripts/seed_categories.py --with-demo-prices
# Agent LLM 冒烟（可选，需 .env 配好 OPENAI_API_KEY + OPENAI_BASE_URL）：小程序问一问发「旧空调多少钱」，
# 期望 LLM 口语化回复 + 按件卡片照常出现；未配置/调用失败时静默走规则引擎（无需额外验证）
```

管理端（`admin/`）：

```bash
cd admin
npm test          # vitest（当前 52 例）
npm run build     # 生产构建（chunk 大小警告为既有项）
```

全链路验收（Git Bash，前置：PG 在线；自起 8010 不碰开发口 8000；对累积库幂等可重复跑）：

```bash
bash scripts/verify-orders.sh        # 尾行 ORDERS SLICE VERIFICATION PASSED 即通过
```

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
