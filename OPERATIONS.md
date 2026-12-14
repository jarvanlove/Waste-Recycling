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
| 管理端所有写操作 401「未授权的管理端请求」 | 浏览器请求头 `X-Admin-Token` vs 服务端 `.env` 的 `ADMIN_TOKEN`；admin 构建时的 `VITE_ADMIN_TOKEN` | 三处保持一致；改了令牌要重建 admin 构建产物 |
| 管理端写操作 503「服务端未配置 ADMIN_TOKEN」 | `.env` 是否存在、变量名拼写 | 补 `ADMIN_TOKEN` 后重启 uvicorn |
| 小程序价目/下单页一直加载失败 | `config.js BASE_URL` 是否指向机器 IP；防火墙入站 8000；`curl http://<IP>:8000/health` 从手机同网段试 | 放行 TCP 8000；BASE_URL 改 `http://<机器IP>:8000` 重新编译预览 |
| 管理端报 CORS 拒绝 | 响应头 `access-control-allow-origin` 缺失；`.env` 的 `CORS_ORIGINS` | `CORS_ORIGINS` 加管理端来源（逗号分隔）后重启 |
| `alembic current` 非 head | 发版漏跑迁移 | `cd server; .\.venv\Scripts\alembic.exe upgrade head` |
| 台账/库存分页随数据量变慢 | `psql` 跑 `EXPLAIN (ANALYZE, BUFFERS)` 沿计划树查 `Sort`/`Incremental Sort`（含 `Limit → Sort`）；或仓库根目录跑 `server/.venv/Scripts/python.exe scripts/db/bench-indexes.py` 在隔离临时库对比 7 个热查询索引 | 确认迁移已到 head（`e6f7a8b9c0d1` 含 `ix_settlements_*` / `ix_inventory_flows_*` 等 7 索引）；跑完 `ANALYZE` 更新统计信息；禁止 `--autogenerate`（模型有既有漂移，索引迁移一律手写）；迁移内置 15s `lock_timeout`，请在低峰窗口执行（普通 `CREATE INDEX` 阻塞写、`DROP INDEX` 阻塞读写，超时自动回滚）；未筛选库存首页无全局时间索引，数据量大时再评估 |
| 启动报端口占用 | `netstat -ano \| findstr :8000` 拿 PID | 结束占用进程；开发机 8010 是 verify 脚本专用口 |
| 结算成功但库存看不到入库 | `GET /api/inventory` 是否有该品类聚合行；库存页「最近入库」note 是否含结算单号 | 正常应自动入库；无行则查 uvicorn 日志该请求是否 5xx |
| 品类删除按钮置灰 | `GET /api/categories` 该行的 `has_refs`/`child_count`（title 提示给原因） | 清理价目/订单/流水/子品类引用后即可删 |

## Data and Backup

备份（每日，Windows 任务计划程序调用 `scripts/db/backup-postgres.ps1`，兼容 PowerShell 5.1 / 7）：

```powershell
# 0. 预演（只解析配置并打印计划，不执行 pg_dump、不清理旧档）
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Work\Waste-Recycling\scripts\db\backup-postgres.ps1" -BackupDir "D:\backup" -Keep 30 -WhatIf

# 1. 手动执行一次（密码优先读已设置的 $env:PGPASSWORD，否则解析根目录 .env 的 DATABASE_URL；不回显密码）
#    默认探测 C:\Program Files\PostgreSQL\16\bin → C:\Work\application\PostgreSQL\16\bin → PATH，无需手动指定 -PgBinDir
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Work\Waste-Recycling\scripts\db\backup-postgres.ps1" -BackupDir "D:\backup" -Keep 30
```

- **原子写入与校验**：每次运行独占 `.dump.<pid>.tmp`，确认 `pg_dump` 退出码为 0、文件非空且前 5 字节严格等于 `PGDMP` custom 格式魔数后，以拒绝覆盖的方式原子改名为 `.dump`；失败自动清理 `.tmp` 并以退出码 1 报错。
- **保留策略**：仅保留 `$BackupDir` 直接子文件中精确匹配 `waste_recycling_yyyyMMdd_HHmmss[_N].dump` 的最近 `-Keep` 份，删除前二次校验父目录与文件名正则，不触碰其他库备份、无关文件与子目录。
- **任务计划程序注册示例**（管理员 PowerShell 执行一次；`-File` 后直接跟脚本参数，**不要**在 `-Argument` 里写 `*>`，否则会被当成脚本参数错位绑定）：

```powershell
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument '-NoProfile -ExecutionPolicy Bypass -File "C:\Work\Waste-Recycling\scripts\db\backup-postgres.ps1" -BackupDir "D:\backup" -Keep 30'
$trigger = New-ScheduledTaskTrigger -Daily -At 02:30
Register-ScheduledTask -TaskName "WasteRecycling-DailyBackup" -Action $action -Trigger $trigger -Description "昨日仓 PostgreSQL 每日备份（保留 30 份）"
# 若需在无人登录时也运行，请在任务计划程序 GUI「常规」勾选「不管用户是否登录都要运行」并指定有 .env 读取与 D:\backup 写权限的账户；
# 如需落盘日志，可将 Execute 改为 cmd.exe、Argument 改为 /c powershell.exe -NoProfile -ExecutionPolicy Bypass -File "..." -BackupDir "D:\backup" -Keep 30 ^>^> "C:\Work\Waste-Recycling\logs\backup.log" 2^>^&1
```

恢复（新机器/误删后）：

```powershell
# 前置：先停 uvicorn（停止一切写入）；密码通过 $env:PGPASSWORD 或 %APPDATA%\postgresql\pgpass.conf 提供，不要写进命令行历史
$env:PGPASSWORD = "<数据库密码>"
& "C:\Program Files\PostgreSQL\16\bin\createdb.exe" -U waste waste_recycling   # 若库不存在
& "C:\Program Files\PostgreSQL\16\bin\pg_restore.exe" -U waste -h 127.0.0.1 -d waste_recycling --clean "D:\backup\waste_recycling_YYYYMMDD_HHMMSS.dump"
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
