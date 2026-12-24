# Architecture

## System Shape

- TODO: document project runtime and framework shape.

## Module Boundaries

| Module | Owns | Must not do |
|---|---|---|
| TODO | TODO | TODO |

## Data / Contract Boundaries

- Data model: PostgreSQL 16 + SQLAlchemy 2 + 手写 Alembic 迁移（禁用 autogenerate 直出）。0.22.0（迁移 `b7c2d8e4f901`）在订单/地址/品类/结算上扩展：`addresses.contact_name/phone`（旧 `contact` 保留兼容）、`categories.unit`（`PriceItem.unit` 为当日快照）、`orders.slot_date/verify_code/contact_name/contact_phone/remark/accepted_at/done_at/cancelled_at`、`settlements.gross_amount/discount_amount/remark`（`amount` 恒等于实付 `gross-discount`）；新表 `credit_records`（赊账 debit/credit 纯流水，`customer_key` 为 `u:<uid>` 或 `p:<phone>`）、`mixed_batches`/`mixed_batch_items`（0.25.0 迁移 `c9e1f2a3b4c5` 增 `mixed_batch_sorts` 拆包批次记录与 `idempotency_key`）与 `inventory_flows.mixed_batch_id`（混装批次与拆包）、`push_subscriptions`/`notification_logs`（订阅消息额度与幂等发送日志）。
- API contract: 下单上门单强制手机号 + 未来时段白名单（`app/slots.py` 统一供下单与改期使用）；`GET /api/admin/orders` 为分页历史查询（与 `/api/admin/orders/export.csv` 共用 `_history_conditions`，CSV 带鉴权 + UTF-8 BOM + 公式注入转义，上限 5000 行），`/api/admin/orders/board` 服务实时看板（`BoardOrderOut` 含 `contact_*`/`verify_code`/`slot_date`/`settle_method`/`settled_at`/`discount_amount`），`PUT /api/admin/orders/{id}/slot` 处理改期（`slot_date` + 三档白名单时段）；`/api/prices/categories` 排除系统内置「混装暂存」（`constants.MIXED_STAGING_NAME`，不可改删、不进价目表，用于混装一口价虚拟库存归属），管理端 `GET /api/categories` 返回 `is_system: bool`（0.26.0 新增，`name == MIXED_STAGING_NAME`）供前端直接标识系统内置行。0.25.0 新增 `/api/admin/credits`（列表 `/export.csv` 导出 `/{customer_key}/records` 明细 `POST /repay` 还款，还款 `pg_advisory_xact_lock` 串行化防超还）、`/api/admin/mixed-batches`（`POST` 一口价建批、`POST /{batch_id}/sort` 行锁批次拆包、尾差 ≤0.5kg `close_remaining` 损耗出库完结）、`GET /api/credits/mine` 与 `POST /api/notify/subscribe`（只累加当前服务器配置模板 ID 且 `result=="accept"` 的额度）；台账接口新增 `kind=credit`/`kind=repay` 筛选及 `month_paid/month_credit/month_repay/month_income/month_cash_net` 字段（还款写 `credit_records(kind="credit")`，台账行映射 `kind="repay"`，不进 income/expense，`month_cash_net = month_income - month_paid + month_repay`）。
- Auth/permission model: 小程序用户为 `Authorization: Bearer` HMAC 会话（`sub=openid`，`sub="admin"` 被拒）或开发期 `mock-` 直通（`MOCK_LOGIN_ENABLED` 开启才有效）；管理端 `require_admin` 为双通道——`ADMIN_TOKEN` 静态头（`X-Admin-Token` 常量时间比较，供 verify 脚本）或 `POST /api/admin/auth/login` 签发的 `sub="admin"` 会话 token（可放 `X-Admin-Token` 或 `Bearer`，默认 TTL 43200s，密码优先取 `site_settings.admin_password_hash`（0.27.0 自助改密写入的 PBKDF2-SHA256 哈希），为空回退 `ADMIN_PASSWORD or ADMIN_TOKEN`；会话 `sub` 为 `admin`（版本 0）或 `admin:v{N}`，改密自增 `site_settings.admin_pwd_ver` 后旧会话 token 立即失效，静态 `ADMIN_TOKEN` 双通道保留）。管理端前端（0.24.0 起）为无状态 SPA 会话层：`api/session.ts` 管理 `sessionStorage` 中的 token 与毫秒过期时间，`api/http.ts` axios 请求拦截器对非 `/admin/auth/login` 请求注入 `X-Admin-Token`，响应拦截器捕获非登录 401 清 session 并通过 router 注册的 handler 跳转 `/login?redirect=<fullPath>`（含防循环）；`router/index.ts` `beforeEach` 无有效 token 即重定向登录页。
- External integrations: 微信 `code2session`（错误 detail 不回传上游 `errmsg`）；问一问 LLM 多供应商主备 + 规则兜底；微信订阅消息（0.25.0 `app/services/notify.py`）模板 ID 只放 `.env`（`WECHAT_TPL_ACCEPT/RESLOT/DONE`），未配置写 `notification_logs(status="skipped")` 不外呼；access_token 内存缓存提前 300s 刷新，消息 data 固定 `thing1`/`character_string2`/`thing3` 三键；额度存 `push_subscriptions`（用户 tap 授权 `accept` 经 `/api/notify/subscribe` +1，发送成功扣减、43101 未订阅清零），`notification_logs` 按 `(order_id, template_type, dedup_key)` 防重；接单/改期/结算在主事务提交后触发，所有外呼异常捕获不阻断订单；非空模板 ID 经 `GET /api/site` 下发供前端决定是否渲染授权入口。

## Test Data Isolation

- `scripts/db/temp_db.py` 是 verify/pytest 的唯一临时库入口：基于 `DATABASE_URL` 的连接信息在 `postgres` 管理库建库，执行 Alembic head 与品类种子，返回显式临时库 URL。
- `scripts/verify-orders.sh` 在启动任何验收段前导出一次性 `waste_recycling_verify_*` URL，使用动态空闲端口和站点唯一标记确认 HTTP 命中本轮实例；`server/tests/conftest.py` 创建 `waste_recycling_pytest_*` 后立即核对实际 engine 与 `current_database()`，提前导入旧 engine 会直接失败。pytest 冻结 session 删除身份后立即移除 `TEMP_DB_URL/TEMP_DB_OWNER_TOKEN/TEMP_DB_OWNER_OID`，普通子进程不得继承会话删库授权。
- 清理只允许匹配 `^waste_recycling_(verify|pytest)_[a-z0-9_]+$` 的库名，并同时核对创建时冻结的数据库 OID、本轮随机令牌和库内 OID；同名建删由 advisory lock 串行化，身份无法证明时保留资源并报错。只有尚未开始所有权提交的建库早期异常可凭创建 OID 清理；INSERT 成功后若提交结果未确认，即使所有权行实际已提交也禁止 DROP，提交确认后迁移若删除所有权表/行同样保留现场并拒绝删库。删除临界区先持有管理库 advisory lock，再锁定目标库 `_temp_db_ownership` 并保持目标连接至 `DROP ... FORCE`，防止核验后的并发删改；删除前还比对管理连接与目标库连接 `pg_control_system()` 的 `system_identifier`/数字地址/端口三元组完全一致，且管理连接前后自身不变，拒绝跨实例/跨端点误删；创建时还在同一管理连接上冻结 `_instance_identity` 三元组写入 `_temp_db_ownership.instance_key`（`system_identifier|address|port`），删除临界区内比对当前管理身份与创建 `instance_key`（不符报「创建时实例身份不符」，兼容无该列的历史测试表），并支持 `_require_no_other_backends=True` 在临界区 `FORCE` 前检查目标库无其他后端连接；引擎设置 `hide_parameters=True`，SQL 异常回显不含所有权 token 绑定参数；非超级用户对目标库执行 `DROP ... WITH (FORCE)` 时偶发超级用户后台/启动进程短暂在场导致 `42501` 终止权限错误，DROP 语句对瞬态 SQLSTATE（`42501`/`55006`/`55P03`/`40P01`）最多重试 5 次且每次在同一 advisory lock 内完整重跑全部 OID/token/所有权/实例核验，非瞬态错误或守卫拒绝绝不重试；异常测试清理只允许恢复该测试明确删除且名称/OID 仍匹配的所有权表，遇到不同 token 或额外行必须保留现场。verify 显式关闭 reload、固定单 worker，并在创建临时库/启动服务前先执行 `check_tree_capability` 预检（`uname` 仅放行 `MINGW*`/`MSYS*`/`CYGWIN*` 且 `taskkill`、`powershell.exe`、`ps`、`awk`、`timeout` 均存在、`ps -W` 与 `ps -W -p "$$"` 表头第 4 列须为 `WINPID`、单行首列 PID 匹配且第 4 列正整数实测成功、GNU `timeout --kill-after=2s 10s` 实测成功，否则拒绝建库）；`stop_pid` 停止服务时同样以 `uname` 识别平台且仅放行 `MINGW*`/`MSYS*`/`CYGWIN*`（`listener_state` 仅支持 Windows 内核监听表）；缺少 taskkill、`uname` 失败/非零退出或返回 `Linux`/`Darwin`/空/其他字符串时一律报 `platform_unrecognized` 失败，绝不降级为普通 kill。再把 Git Bash MSYS PID 映射为 Windows WINPID并以有界 `taskkill` 回收进程树，再用直连 HTTP + Windows 监听表确认主服务/可选实弹端口无服务：任意有效 HTTP 响应头（含 500）即判存活且不读取正文，HTTP 500 或静默监听均拒绝删库，只有监听表查询正常且显式返回 `CLOSED` 才放行，任何进程/解析异常均为未知；整个探针另有 8 秒墙钟，慢状态行/慢响应头滴流超时同样按未知拒绝删库。所有验收 curl 禁用用户配置与代理，最后 `DROP DATABASE ... WITH (FORCE)`；pytest session 结束 dispose engine 后删库。verify 在首次外部程序前 `set +a` 并清除继承授权，URL/token/OID 回执冻结时显式 `export -n` 且保持 Shell 私有 readonly，uvicorn/npm/Node/pytest 等无关后代均不可见；仅最终删除子 Shell 内置 `export` 后直接 `exec` Python，敏感值不进入外部 `env` 或其他程序 argv，数据库密码不进入命令行或 xtrace；Alembic 子进程显式使用本仓库 `server/alembic.ini`，覆盖外部 `ALEMBIC_CONFIG`；迁移/种子/纯进程子进程统一移除 `TEMP_DB_*` 删除授权，Windows 上先由 base Python 以 `-I -S` 启动只等待门文件的 stdlib 受信任闸，禁用环境路径、`site`、`.pth` 与 `sitecustomize`，父进程将真实闸进程纳入带 `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` 的 Job Object 后才开门按原环境执行原命令；这同时避免 venv `python.exe` 二次启动器造成的错误 PID 绑定、解释器初始化钩子和“先运行业务命令、后绑定 Job”的后代逃逸窗口。根进程正常、非零、超时或异常退出都统一查询 Job 活动 PID，必要时用 `TerminateJobObject` 回收全部后代；独立进程安全状态只在最终 Job 空证明和 `close()` 都成功后成立，任何后续文件清理异常或 `BaseException` 都不能把未证明状态掩盖成普通异常，未证明时统一抛出 `ProcessTreeCleanupError` 并保留临时库，禁止异常清理继续 DROP；Windows 文件/目录准备阶段尚未 `Popen()` 时不伪报进程树未知，只在实际启动前切换未证明状态，保留启动结果不确定时的禁删保护。品牌迁移测试遇同一专用异常同样保留数据库，测试清理只使用创建阶段独立冻结的 token/OID，不得从当前目标回读删除授权。测试与验收不得依赖开发库数据或快照恢复。

- **删除授权的威胁边界**：advisory lock、所有权表锁与最终 OID 复核约束合作方及普通并发写入，但 PostgreSQL 没有“按 OID DROP DATABASE”。拥有同等数据库管理权限的非协作连接仍可在最终查询与按名称 DROP 之间 FORCE 删除并同名重建，本实现不宣称抵御这种特权替换。临时库管理连接/角色只能由本脚本独占使用，运行期间禁止外部并发 `DROP`/`RENAME`/`CREATE`；能取得该管理角色者本就可直接删除开发库，必须按主机与角色权限边界保护，而不是把表锁当作对特权管理员的防护。


- **小程序截图 QA 托架（`qa/mp-harness/`）**：`capture.py` 只经 `temp_db.create_temp_db("verify")` 建一次性临时库并在 `finally` 中先 `terminate` 自己启动的 uvicorn/`serve.py` 子进程再强删临时库；uvicorn 绑定系统分配的空闲端口（非 8000），`serve.py` 强制要求 `--api-port` 且拒绝代理到 8000；托架前端请求经 `runtime.js` 重写同源并代理到该临时后端，问一问固定 `llm_provider="rule"` 纯规则引擎保证零外呼；`runtime.js` 含 `requestSubscribeMessage` 桩（记入 `__wxCalls`），`capture_loop.py` 验证刀 5 欠款与订阅授权上报；管理端刀 5 托架为 `qa/admin-harness/run_loop_qa.py` + `capture_loop.py`（同模式隔离临时库并断言开发库 7 张业务表计数不变）。`dist/` 为 gitignored 构建产物。

## Invariants

- Do not change module boundaries without updating this file.
- Do not change public behavior without updating tests or acceptance criteria.
- Do not introduce new infrastructure without an explicit task and rationale.

## When To Update This File

Update this file when:

- Module boundaries, data flow, API contracts, auth boundaries, or external integrations change.
- A new runtime, service, queue, database, storage layer, or deployment dependency is introduced.
- A repeated implementation rule should become a durable architecture constraint.

For significant decisions, add an ADR in `docs/adr/` and optionally summarize it in the project wiki decisions page.

## Architecture Decisions

Record durable architecture decisions in `docs/adr/` or the project wiki decisions page.
