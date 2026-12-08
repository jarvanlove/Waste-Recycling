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
| 启动报端口占用 | `netstat -ano \| findstr :8000` 拿 PID | 结束占用进程；开发机 8010 是 verify 脚本专用口 |
| 结算成功但库存看不到入库 | `GET /api/inventory` 是否有该品类聚合行；库存页「最近入库」note 是否含结算单号 | 正常应自动入库；无行则查 uvicorn 日志该请求是否 5xx |
| 品类删除按钮置灰 | `GET /api/categories` 该行的 `has_refs`/`child_count`（title 提示给原因） | 清理价目/订单/流水/子品类引用后即可删 |

## Data and Backup

备份（每日，任务计划程序）：

```powershell
& "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe" -U waste -h 127.0.0.1 -F c -f "D:\backup\waste_%DATE:~0,4%%DATE:~5,2%%DATE:~8,2%.dump" waste_recycling
# 保留策略：同名按月滚动，或脚本里保留最近 30 份
```

恢复（新机器/误删后）：

```powershell
& "C:\Program Files\PostgreSQL\16\bin\createdb.exe" -U waste waste_recycling   # 若库不存在
& "C:\Program Files\PostgreSQL\16\bin\pg_restore.exe" -U waste -d waste_recycling --clean "D:\backup\waste_YYYYMMDD.dump"
# 恢复后：cd server && .\.venv\Scripts\alembic.exe upgrade head（确保版本到 head）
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
