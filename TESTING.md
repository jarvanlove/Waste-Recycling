# Testing

## Commands

后端（`server/`，venv 已装依赖）：

```bash
cd server
./.venv/Scripts/python.exe -m pytest -q            # 单元/接口测试（当前基线 271 例；自动建删 waste_recycling_pytest_* 临时库，agent LLM Fake 零触网）
./.venv/Scripts/alembic.exe current                # 必须是 (head)
# 迁移改动强制往返验证：先 downgrade -1 再 upgrade head（deploy 前必跑）
./.venv/Scripts/python.exe scripts/seed_categories.py --with-demo-prices
# Agent LLM 冒烟（可选，需 .env 配好 MINIMAX_API_KEY / DEEPSEEK_API_KEY）：小程序问一问发「旧空调多少钱」，
# 期望 LLM 口语化回复 + 按件卡片照常出现；未配置/调用失败时静默走规则引擎（无需额外验证）
```

管理端（`admin/`）：

```bash
cd admin
npm test          # vitest（当前 16 文件 111 例，覆盖登录/401/权限、看板改期与历史、称重抹零与幂等锁单、赊账与混装及打印、还款/混装/拆包纯计算、价目批量保存、设置单位 listbox 与 LLM）
cd .. && PYTHONIOENCODING=utf-8 ./server/.venv/Scripts/python.exe qa/admin-harness/run_loop_qa.py
# 刀 5 业务闭环实拍托架：隔离临时库播种赊账/还款/混装批次 → Playwright 走查超还拦截、真实还款、赊账挂账小票与打印媒体、
# 混装一口价入账、拆包键盘 listbox/超拆/尾差完结与库存总重守恒、台账筛选及手机 390 全流程，输出至 docs/design/qa/ 与 admin-loop-harness-result.json
npm run build     # 生产构建（已移除 element-plus，产物不含 VITE_ADMIN_TOKEN）
cd .. && PYTHONIOENCODING=utf-8 ./server/.venv/Scripts/python.exe qa/admin-harness/run_admin_qa.py
# 管理端全链路实拍托架：自动建隔离临时库 + 起空闲端口真实 uvicorn + 静态托管 admin/dist + 真实 API 播种
# 调用系统 Python Playwright（capture.py）产出 1440×900 与 390×844 截图至 docs/design/qa/<u1-id>/ 与
# docs/design/qa/admin-harness-result.json（交互 checks + 各页 scrollWidth/原生控件数/字号实测）；
# 结束时自动销毁临时库、只终止自己持有的 uvicorn 进程句柄，并校验开发库 orders/settlements/sales/inventory_flows 计数不变
```

小程序页面测试与真实页面截图托架（Git Bash）：

```bash
(cd miniprogram && for f in scripts/test-*.mjs scripts/check-structure.mjs; do node "$f" || exit 1; done)
python qa/mp-harness/capture.py   # 需系统 Python 已装 playwright；自动建删临时库并起空闲端口服务，输出截图与 harness-metrics.json 到 docs/design/qa/
python qa/mp-harness/capture_loop.py   # 刀 5：下发非空测试模板 ID 播种赊账与部分还款，实拍 375 我的欠款展开与订单详情开启提醒（含订阅上报与空模板隐藏校验），输出 mp-loop-harness-result.json
```

全链路验收（Git Bash，前置：PG 在线；自动建删 `waste_recycling_verify_*` 临时库，动态空闲端口 + 站点唯一标记校验实例，不触开发库）：

```bash
bash scripts/verify-orders.sh                    # 尾行 ORDERS SLICE VERIFICATION PASSED 即通过
VERIFY_LLM_LIVE=1 bash scripts/verify-orders.sh  # 可选：动态端口追加真微信 code 422 + MiniMax/DeepSeek 官方模型列表实弹（耗 token）
```

`verify-orders.sh` 主入口通过 `scripts/db/temp_db.py` 创建一次性临时库并导出 `DATABASE_URL`，统一 `cleanup()` EXIT trap 先确认单 worker 服务进程退出再强删临时库；业务断言按域位于 `scripts/verify/{00-infra,10-orders,20-ledger-inventory,25-credits-mixed-notify,30-outbound-idempotency,40-addresses-session,50-agent-llm,60-site-categories,70-test-suites,90-llm-live}.sh`（顶层 `source` 共享变量，测试段显式重置 cwd）。临时库销毁要求 `waste_recycling_(verify|pytest)_*` 白名单 + 创建时冻结 OID + 本轮随机令牌 + 库内 OID 匹配，同名建删使用 advisory lock；仅尚未开始所有权提交的建库早期异常允许无所有权行清理；INSERT 成功后提交结果未确认时，即使库内所有权行实际完整也禁止 DROP，提交后表/行丢失同样拒绝。verify 在首次外部程序前 `set +a` 并清除继承授权，URL/token/OID 回执冻结时显式 `export -n` 且保持 Shell 私有 readonly，uvicorn/npm/Node/pytest 等无关后代均不可见；仅最终 drop 子 Shell 内置 `export` 后直接 `exec` Python，敏感值不进入外部 `env` 或其他程序 argv；xtrace 全程关闭，`PYTHONOPTIMIZE` 与外部 `PYTEST_ADDOPTS` 均清除；Alembic 显式固定本仓库 ini；迁移/种子子进程统一移除 `TEMP_DB_*` 删除授权；pytest conftest 冻结 session 身份后也立即移除三项环境，普通子进程不得继承会话删库授权；Windows 上先由 base Python 以 `-I -S` 启动只加载 stdlib 的受信任等待闸，禁用启动钩子和 `sitecustomize`，父进程将闸绑定 kill-on-close Job 后才开门按原环境执行原命令，避免 venv 二次启动器、解释器初始化及绑定前后代逃逸；根进程所有退出路径都统一复核 Job 活动 PID 并有界回收，独立的进程安全状态只有在最终 Job 空证明和 close 都成功后才允许清理，后续文件异常或中断不能掩盖未证明状态，未证明时抛出专用异常并保留临时库；禁止异常清理继续 DROP；品牌迁移测试也遵守该禁删边界，测试清理只使用创建时冻结的 token/OID。uvicorn 显式 `UVICORN_RELOAD=0 WEB_CONCURRENCY=1 --workers 1`，Windows 停止时在创建临时库前已由 `check_tree_capability` 预检 `uname` 平台（仅放行 `MINGW*`/`MSYS*`/`CYGWIN*`）及 `taskkill`/`powershell.exe`/`ps`/`awk`/`timeout` 存在性、`ps -W` 与 `ps -W -p "$$"` 表头第 4 列 `WINPID`、单行首列 PID 匹配且第 4 列正整数实测、GNU `timeout --kill-after=2s 10s` 同参数能力，未知平台或缺回收工具拒绝建库/起服务；`stop_pid` 停止时也先以 `uname` 识别平台且仅放行 Windows Git Bash 白名单（`MINGW*`/`MSYS*`/`CYGWIN*` 走 Windows 进程树），缺少 taskkill、`uname` 失败、返回非零 rc 或空/其他平台输出（含 `Linux`、`Darwin`、`Windows_NT` 字样）一律报 `platform_unrecognized` 直接失败（因 `listener_state` 仅实现 Windows 内核监听表证明），绝不降级普通 kill；再把 MSYS PID 映射为 WINPID，两次 `taskkill` 均有 10 秒硬超时，再用直连 HTTP + 内核监听表复查（HTTP 500/静默监听均判存活，任意有效 HTTP 响应头（含 500）即判存活且不读取正文，只有 PowerShell 正常执行且明确输出 `CLOSED` 才以专用码 10 放行，启动/解析/Python 异常一律拒绝；整个探针有 8 秒外层墙钟，慢状态行/响应头滴流超时返回未知并拒绝 DROP）；所有本机 curl 使用 `-q --noproxy '*'`，忽略用户配置和代理；继承的 `LIVE_BASE` 在入口清空。pytest 另以 JUnit 对比 `scripts/verify/pytest-test-baseline.txt` 的完整测试标识（以 `scripts/verify/pytest-test-baseline.txt` 当前条目数为准，当前为 271），要求全树唯一 testsuite、统计属性完整且为非负整数、testcase 全部直接属于该套件，根 `testsuites` 如提供汇总属性则必须四项完整并与唯一套件一致，skipped/failures/errors=0、全树无任何 failure/error/skipped 结果节点（包括嵌套、套件孤立或带 XML 命名空间的同名节点；不支持的元素或属性命名空间直接拒绝），且无缺失/意外/重复；全部临时库安全测试及清洗/品牌关键测试存在；新增、删除或改名测试必须同步审查基线。成功验收删除 `mktemp` 分配的动态 uvicorn 日志与 JUnit XML，失败保留并输出路径，同 PID 的后续验收也不能覆盖历史证据。开发库不再需要 LLM/站点配置快照恢复。

安全故障证据位于 `scripts/verify/faults/`：JUnit 畸形结构（`junit-results.py` 28 项）、verify 授权/CIM 回执/仓库根/首子进程环境与临时目录隔离/优化模式硬门/`run_injected` 基于 `temp_db` Job Object + base Python `-I -S` 启动闸 + `run:` 默认禁删键（仅 Job 空证明、close、读回输出文件全部成功才移除；Job 无法清空/读文件异常均保留禁删键，并附真实孙进程整树终止测试）/`_drop_fault_db` 禁删守卫与删库失败传播/P/Invoke `OpenProcess` 显式内核句柄 + `GetProcessTimes`（与冻结 `StartTime` 同源 Ticks）+ `QueryFullProcessImageNameW` + `TerminateProcess` + `CloseHandle` 三态回收、`(pid,ticks)` 单次去重、PID 复用不误杀不阻 DROP、调用前默认写入 `psql:` 禁删键仅白名单回执移除（空输出/超时/非零 rc 均阻 DROP）/本人进程杀不掉阻 DROP 单测与负向对照（`security-boundaries.py`）、冻结观察端点（`observer-endpoint.py`，传入 `fault_base_url` 与 `fault_db_name` 核 `observer_url.database` 为临时库，每轮必跑）、死根/备份输入/平台白名单/解码前后双哈希与 `$finalStream` 删前复核失败隔离坏档+Dispose 顺序/统一非覆盖 `Move-BackupToQuarantine` helper/锁内暂存清理/快照超时预算/建库前平台能力预检与 `stop_pid` 首列 PID 行绑定及 `--kill-after` 一致性（负向用例用磁盘计数哨兵文件断言零杀树调用，并附剥离行校验后哨兵计数 >0 的变异对照）（`backup-service-boundaries.py`）、真实备份并发（`backup-concurrency.py`，根进程 `poll()` 未清零拒 DROP、清理不在所有权核验前 `pg_cancel_backend` 仅被动等待后端退出、连接锁与 engine 在 finally 关闭、`drop_temp_db` 传 `_require_no_other_backends=True` 在删除临界区内检查无其他后端）、快照/保留故障矩阵（`backup-cleanup-failure.py` 18 场景 × pwsh 7 与 Windows PowerShell 5.1 = 36 组：矩阵自身创建独立 `waste_recycling_verify_*` 临时库并在建库后立即注册 atexit 再查端点，正常路径含 `BACKUP_SCENARIO` 单场景均在末尾显式删库验证成功、失败则非零退出；每轮注入独立 `TEMP`/`TMP`；6 个取消/回执故障白名单外场景若 `script_leftovers` 非空在测试兜底前直接判失败；场景含 `post-publish-tamper-window`（删历史前写入被持有句柄 OS 锁阻止、rc=0 新档保留）、`post-publish-pre-open-corrupt`（Move 后打开前篡改，删前复核失败隔离坏档不占 Keep 配额、旧基准不动，Keep=2 下一轮保留基准 A + 新 C）、`post-publish-quarantine-still-locked`（真实持 `FileShare.None` 流使隔离 Move 失败落 `.quarantine-pending` 持久标记，ctypes 外部独占锁持有时下一轮报 `quarantine_pending_still_locked` 且基准 A 不动，放锁后轮内重试隔离坏 B 并保留 `{A,D}`）、`pre-freeze-corrupt` 改为破坏首字节 `PGDMP` 魔数保证确定性拒绝（消除中点字节偶落非压缩区导致解码假绿）、`retention-postcheck-quarantine`（覆盖删后终检哈希漂移隔离分支）、`post-decode-tamper-window`（阻止/成功互斥，阻止分支核新路径归属与未篡改摘要，成功分支核旧档 `previous_hash` 与双哈希报错）及原冻结前损坏、隔离/保留故障、暂存强杀等，篡改注入只捕 `WriteAllBytes` 的 `System.IO.IOException`；全量末尾自动执行 SHA-256 比较、helper 内不隔离直接删坏档、遇错即中止删除循环、抹除 `.quarantine-pending` 持久标记四项变异自检（子进程均须证明 `fault_temp_db_dropped=` 且 stderr 无保留失败）及双宿主正常 `-WhatIf` rc=0 零发布回归）及双宿主超时/输出上限（`backup-timeout.ps1`）。孤儿 psql 回收经 `OpenProcess` 句柄 `GetProcessTimes` Ticks（同源冻结 `StartTime`）+ `QueryFullProcessImageNameW` 路径核验后句柄 `TerminateProcess` 并等待退出，PID 复用（创建 Ticks 不同或句柄已 signaled）不误杀也不阻塞删库，身份未知或本人进程未确认退出一律保留 `psql:` `_drop_forbidden_reasons` 禁 DROP；本地存活检查按 `psql.exe` 映像名+PID 匹配。它们随源码进入对抗审查；运行产物仍只写 `.reviews/`、GUID 临时目录和独立备份测试目录。所有独立 Python 故障入口必须在任何业务动作前拒绝 `PYTHONOPTIMIZE`，必要同步调用不得放在 `assert`。

工程化自检（0.19.0）：

```bash
# 注意：scripts/review.sh 及一切 Codex/adversarial-review 复审自 2026-12-23 起按用户铁令彻底停用，验收只看测试+构建+真实页面截图证据。
bash scripts/verify-orders.sh   # 隔离临时库全链路验收（含 70-test-suites.sh 自动循环跑全部 miniprogram/scripts/test-*.mjs 与 check-structure.mjs）
pwsh -NoProfile -File scripts/db/backup-postgres.ps1 -BackupDir "C:\Work\backups\waste-recycling" -DeploymentId development -WhatIf   # 备份预演（本机无 D 盘，必须显式指定可用目录）
```

数据库索引基准（0.20.0，仓库根目录执行；只建删 `waste_recycling_bench_<pid>` 临时库，不动开发库）：

```bash
server/.venv/Scripts/python.exe scripts/db/bench-indexes.py   # 29 万行合成数据，16 条热查询 EXPLAIN (ANALYZE, BUFFERS) 前后对比 → .reviews/index-bench/<ts>/report.md
```

新增索引改动时同步核对 `server/tests/test_indexes.py`（模型 metadata ↔ 迁移 `INDEXES` ↔ 临时测试库 `inspect` 三方一致，且品类+方向倒序查询无顶层 `Sort`）；禁止对存在既有漂移的模型直接跑 `--autogenerate`。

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
