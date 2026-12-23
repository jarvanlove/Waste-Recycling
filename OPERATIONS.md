# Operations

## Runtime Checks

| 组件 | 检查命令 | 正常表现 |
|---|---|---|
| PostgreSQL | `& "C:\Program Files\PostgreSQL\16\bin\pg_isready.exe" -h 127.0.0.1 -U waste` | `accepting connections` |
| 后端 | `curl http://localhost:8000/health` | `{"status":"ok"}` |
| 迁移版本 | `cd server; .\.venv\Scripts\alembic.exe current` | 结尾 `(head)` |
| 管理端 | 浏览器打开管理端地址，看「价目表」出数据 | 今日价目行渲染 |

日志位置：uvicorn 输出（任务计划程序重定向到 `logs\uvicorn.log`，开发时终端直出）；PostgreSQL 日志在 PG data 目录 `log\`。小程序端问题先看微信开发者工具 Console（`utils/request.js` 的 4xx/5xx 会 reject 带 detail）。

## Common Incidents

| 症状 | 检查 | Likely fix |
|---|---|---|
| 管理端页面反复跳回 `/login` 或提示会话失效 | 会话是否满 12h 过期；服务端 `.env` 的 `SESSION_SECRET` 是否被轮换；浏览器请求头 `X-Admin-Token` 是否带会话 token | 在登录页重新输入 `ADMIN_PASSWORD`（未配回退 `ADMIN_TOKEN`）登录即可；前端无需重建（0.24.0 已无 `VITE_ADMIN_TOKEN`） |
| 管理端登录接口 503 | `.env` 是否缺 `SESSION_SECRET` 或未配置任何管理口令 | 补强随机 `SESSION_SECRET`（`python -c "import secrets;print(secrets.token_hex(32))"`）与 `ADMIN_PASSWORD` 后重启 uvicorn |
| 管理端写操作 503「服务端未配置 ADMIN_TOKEN」 | `.env` 是否存在、变量名拼写 | 补 `ADMIN_TOKEN` 后重启 uvicorn |
| 小程序价目/下单页一直加载失败 | `config.js BASE_URL` 是否指向机器 IP；防火墙入站 8000；`curl http://<IP>:8000/health` 从手机同网段试 | 放行 TCP 8000；BASE_URL 改 `http://<机器IP>:8000` 重新编译预览 |
| 管理端报 CORS 拒绝 | 响应头 `access-control-allow-origin` 缺失；`.env` 的 `CORS_ORIGINS` | `CORS_ORIGINS` 加管理端来源（逗号分隔）后重启 |
| `alembic current` 非 head | 发版漏跑迁移 | `cd server; .\.venv\Scripts\alembic.exe upgrade head` |
| 台账/库存分页随数据量变慢 | `psql` 跑 `EXPLAIN (ANALYZE, BUFFERS)` 沿计划树查 `Sort`/`Incremental Sort`（含 `Limit → Sort`）；或仓库根目录跑 `server/.venv/Scripts/python.exe scripts/db/bench-indexes.py` 在隔离临时库对比 7 个热查询索引 | 确认迁移已到 head（`e6f7a8b9c0d1` 含 `ix_settlements_*` / `ix_inventory_flows_*` 等 7 索引）；跑完 `ANALYZE` 更新统计信息；禁止 `--autogenerate`（模型有既有漂移，索引迁移一律手写）；迁移内置 15s `lock_timeout`，请在低峰窗口执行（普通 `CREATE INDEX` 阻塞写、`DROP INDEX` 阻塞读写，超时自动回滚）；未筛选库存首页无全局时间索引，数据量大时再评估 |
| 启动报端口占用 | `netstat -ano \| findstr :8000` 拿 PID | 结束占用进程；verify 自动选择动态空闲端口并校验实例身份 |
| 结算成功但库存看不到入库 | `GET /api/inventory` 是否有该品类聚合行；库存页「最近入库」note 是否含结算单号 | 正常应自动入库；无行则查 uvicorn 日志该请求是否 5xx |
| 品类删除按钮置灰 | `GET /api/categories` 该行的 `has_refs`/`child_count`（title 提示给原因） | 清理价目/订单/流水/子品类引用后即可删 |

## Data and Backup

备份（每日，Windows 任务计划程序调用 `scripts/db/backup-postgres.ps1`，兼容 PowerShell 5.1 / 7）：

```powershell
# 0. 预演（创建短时独占锁和只读快照，结束核验后端与临时文件清理；不写备份、不轮换历史；正常预演退出码 0）
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Work\Waste-Recycling\scripts\db\backup-postgres.ps1" -BackupDir "C:\Work\backups\waste-recycling" -Keep 30 -DeploymentId "development" -WhatIf

# 1. 手动执行一次（密码优先读已设置的 $env:PGPASSWORD，否则解析根目录 .env 的 DATABASE_URL；不回显密码）
#    默认探测 C:\Program Files\PostgreSQL\16\bin → C:\Work\application\PostgreSQL\16\bin → PATH，无需手动指定 -PgBinDir
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Work\Waste-Recycling\scripts\db\backup-postgres.ps1" -BackupDir "C:\Work\backups\waste-recycling" -Keep 30 -DeploymentId "development"
```

- **原子写入与校验**：每次运行独占 `.dump.<pid>.tmp`，确认 `pg_dump` 退出码为 0、文件非空且前 5 字节严格等于 `PGDMP` custom 格式魔数后，以拒绝覆盖的方式原子改名为 `.dump`；失败自动清理 `.tmp` 并以退出码 1 报错。
- **实例/部署身份与保留策略**：清除继承的 `PGHOSTADDR`/`PGSERVICE`/`PGSERVICEFILE` 等连接覆盖并在结束后恢复。`-Database` 只接受普通库名 `[A-Za-z0-9_.$][A-Za-z0-9_.$-]*`，禁止前导连字符并拒绝 libpq 连接串、URI、空白和引号；`pg_dump` 以显式 `--dbname=<值>` 绑定数据库，不把库名作为可解释为选项的位置参数；`psql -X` 禁止启动文件，保持只读 `REPEATABLE READ` 事务，同时读取真实 `system_identifier`、backend PID、数字 server addr/port 与 `pg_export_snapshot()`；`pg_dump` 和后续控制连接统一使用首轮冻结的数字端点，取消 SQL 内绑定原 `system_identifier`、实际数字地址/端口、backend PID 和唯一 application_name，必须唯一返回 `system_identifier|t`；消失核验只允许原实例 `system_identifier|1` 继续等待、原实例 `system_identifier|0` 成功，其他回执立即失败，空回执、错实例或格式异常均判失败，DNS/路由变化不得误判清理成功。快照持有者使用唯一 `application_name`，服务端 `statement_timeout`/`idle_in_transaction_session_timeout` 均为 1 小时（覆盖 `pg_dump` 900s + `pg_restore` 900s + 哈希/排队余量，避免解码/哈希超过 15 分钟时被服务端提前杀会话）；`pg_dump` 有 900 秒进程级总期限，控制 psql 每次 20 秒；外部进程与快照持有者的 stdout/stderr 都重定向到临时文件，统一按读取开始时的文件长度且每路最多 1 MiB 获取身份行和诊断，后代持续追加也不能延长读取或突破上限；后代继承输出句柄不会造成管道 EOF 无界等待，超时强杀后必须确认本地进程退出，通用执行器、快照 SQL/stdout/stderr 与失败 dump 临时文件均在创建后立即登记并逐个删除，任一路径删除失败必须明确报错且任务失败，不得静默残留；服务端取消失败与本地 psql 回收分别记录错误，本地回收无条件执行，不能只凭本地 psql 退出判断后端消失；主备份与清理同时失败时统一报告 primary/cleanup 两类原因，不得互相覆盖。每个部署+实例写入独立的 `$BackupDir\pg_<system_identifier>_<deployment>_<deploymentHash>\` 子目录；`-DeploymentId` 默认 `development`，物理克隆/恢复验证实例共享备份根时必须另设唯一值。文件名包含原始数据库名 SHA-256 前 16 位。锁文件只以部署+数据库为键，真实路径与 junction 共用同一物理锁，覆盖快照、发布和保留清理全过程；候选 dump 先写入 `$candidateTmp` 临时文件，先以 `FileShare.Read` 打开候选文件句柄（禁止外部写入/删除共享），计算解码前长度与 SHA-256，持同一不可写句柄运行 `pg_restore -f NUL` 完整解码全部数据块，再在同一句柄上重算长度与 SHA-256，两者一致才证明解码窗口内未被篡改（解码前损坏或解码后篡改均拒绝进入轮换），随后移入非轮换命名空间的 `<name>.dump.candidate` 暂存文件；只在 primary、服务端/本地快照清理和临时文件清理全部成功、且暂存档再次通过长度+SHA-256+PGDMP 复核后，才原子 Move 为正式 `$finalPath` `.dump`（强杀或中途失败的运行只留 `.candidate`/临时文件由 finally 清理，绝不进入正式轮换、不占 `Keep` 配额）。原子 Move 发布 `$finalPath` 后立即以 `FileShare.Read` 打开 `$finalStream` 句柄（拒绝外部写入/删除/按路径改名共享）并持有到删后终检结束，**在删除任何旧档之前**先从该句柄复核长度+SHA-256 与冻结值一致（不一致报 `final_artifact_invalid_before_retention` 且不删除任何历史归档），杜绝外部篡改新档而旧档已被删导致的零恢复点窗口；若 Move 发布到首次打开/复核之间被篡改或文件不可读导致首次校验失败，脚本会先释放句柄再将该坏档隔离移出正式目录（统一 helper `Move-BackupToQuarantine`），报 `final_artifact_invalid_before_retention` 且不删除任何旧档，坏档不会留在正式轮换中占用 `Keep` 名额挤掉好旧档；若隔离 Move 因外部进程持有 `FileShare.None` 独占锁等原因失败，脚本立即写入 `<finalPath>.quarantine-pending` 持久标记（内容为本档路径），后续每轮真实备份在持有同一备份锁且未做任何历史淘汰前扫描该标记：坏档仍在则重试隔离，仍被锁定则抛 `quarantine_pending_still_locked` 中止本轮以保护旧档配额，坏档已移走（或已不存在）后才删除标记，标记指向路径不在本归档目录或不匹配正式命名模式则报 `quarantine_pending_marker_invalid`；删后终检的读取异常与长度/SHA-256 不符统一走同一释放句柄→隔离（失败写 `.quarantine-pending` 标记）→报 `final_artifact_invalid_after_retention` 分支；保留清理全程仍持同域独占锁与该句柄，从历史归档中保留 `Keep-1` 份，旧档未来时间戳或时钟回拨也不能淘汰新档；历史删除逐档独立 try/catch，个别旧档被占用/删除失败不会跳过后续旧档清理或新档终检，最终抛 `retention_cleanup_failed`，但**已验证完整的新档保留在正式轮换中作为可用恢复点**。删除循环完成后、释放锁返回成功前再次复核本轮新档的长度+SHA-256+PGDMP，仅新档自身复核失败才先释放 `$finalStream` 句柄（Windows 下持有 `FileShare.Read` 句柄会阻止 Move）再将其改名为带唯一 GUID 且不带 `-Force` 的 `<safeDb前20字符>.dump.<guid>.quarantine`（缩短前缀避免 Windows PowerShell 5.1 `Move-Item` 超 260 字符 MAX_PATH 失败）（不覆盖历史隔离证据、不匹配 `$namePattern`、不占 `Keep` 配额）并报 `final_artifact_invalid_after_retention`（**注意：删后复核报错不会、也无法回滚上方已执行的历史归档删除**，运维需据报错立即人工核查现存归档）；未发布的 `.candidate` 暂存档在释放备份锁之前由 finally 清理并汇总 `staging_cleanup_failed`（不掩盖主异常）；正常 `-WhatIf` 预演在快照与临时文件清理核验通过后以退出码 0 结束并打印「WhatIf 预览完成」，若清理失败仍非零报错。既有其他目录/其他库归档不参与自动清理。
- **任务计划程序注册示例**（管理员 PowerShell 执行一次；`-File` 后直接跟脚本参数，**不要**在 `-Argument` 里写 `*>`，否则会被当成脚本参数错位绑定）：

```powershell
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument '-NoProfile -ExecutionPolicy Bypass -File "C:\Work\Waste-Recycling\scripts\db\backup-postgres.ps1" -BackupDir "C:\Work\backups\waste-recycling" -Keep 30 -DeploymentId "development"'
$trigger = New-ScheduledTaskTrigger -Daily -At 02:30
Register-ScheduledTask -TaskName "WasteRecycling-DailyBackup" -Action $action -Trigger $trigger -Description "仓笑 PostgreSQL 每日备份（保留 30 份）"
# 若需在无人登录时也运行，请在任务计划程序 GUI「常规」勾选「不管用户是否登录都要运行」并指定有 .env 读取与 C:\Work\backups\waste-recycling 写权限的账户；
# 如需落盘日志，可将 Execute 改为 cmd.exe、Argument 改为 /c powershell.exe -NoProfile -ExecutionPolicy Bypass -File "..." -BackupDir "C:\Work\backups\waste-recycling" -Keep 30 -DeploymentId "development" ^>^> "C:\Work\Waste-Recycling\logs\backup.log" 2^>^&1
```

恢复（新机器/误删后）：

```powershell
# 前置：先停 uvicorn（停止一切写入）；密码通过 $env:PGPASSWORD 或 %APPDATA%\postgresql\pgpass.conf 提供，不要写进命令行历史
$env:PGPASSWORD = "<数据库密码>"
& "C:\Program Files\PostgreSQL\16\bin\createdb.exe" -U waste waste_recycling   # 若库不存在
& "C:\Program Files\PostgreSQL\16\bin\pg_restore.exe" -U waste -h 127.0.0.1 -d waste_recycling --clean "C:\Work\backups\waste-recycling\pg_7532417587154641800_development_ed89cab665c20a14\waste_recycling_2cf0e22937a70594_YYYYMMDD_HHMMSS.dump"
Remove-Item Env:\PGPASSWORD
# 恢复后：cd server && .\.venv\Scripts\alembic.exe upgrade head（确保版本到 head），再重启 uvicorn
```

## Maintenance Rules

- Prefer targeted restarts over full restarts.（改 `.env`/代码才重启 uvicorn；只改 admin 构建产物则只刷新静态托管。）
- Do not run destructive commands without verified target paths and explicit task scope.（`pg_restore --clean`、`alembic downgrade`、删品类属此类。）
- Record repeatable operations in this file instead of leaving them in chat history.
- 本机开发禁止 Docker；生产 Windows 单机同样原生服务。

## When To Update This File

Update this file when:

- Logs, health checks, common incidents, backup/restore, monitoring, or maintenance commands change.
- A bug investigation teaches a repeatable diagnostic or prevention step.
