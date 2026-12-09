# Deployment

## Environments

| 环境 | 机器 | 说明 |
|---|---|---|
| Local development | 开发机（Windows） | 本仓库默认形态；PostgreSQL 本机 `pg_ctl` 直启，**禁止 Docker** |
| Production | 店里一台 Windows 电脑常开 | 与开发同形态（原生服务），仅配置不同；无 staging |

生产拓扑（单机）：PostgreSQL 16（5432，`pg_ctl` 常驻）→ uvicorn（8000）→ 管理端 `vite build` 产物静态托管（80 或 5173）→ 小程序经局域网访问 `http://<机器IP>:8000`（`miniprogram/config.js BASE_URL`）。

`docker-compose.yml` 仅保留作 Linux 部署参考（内含 db 服务定义），Windows 单机部署不使用。

## Deploy Steps（店里 Windows 常开机，首次）

前置：安装 Python 3.10+、Node 18+、PostgreSQL 16（装时记下 data 目录），机器固定局域网 IP（或在路由器绑定 DHCP 保留）。

```powershell
# 1. 拉代码
git clone git@github.com:jarvanlove/Waste-Recycling.git C:\Work\Waste-Recycling
cd C:\Work\Waste-Recycling

# 2. 数据库（PG 16 本机，替代 Docker）
& "C:\Program Files\PostgreSQL\16\bin\pg_ctl.exe" start -D "<data目录>"
# 首次建库（若安装时未建）：psql -U postgres → CREATE ROLE waste LOGIN PASSWORD 'waste' CREATEDB; → CREATE DATABASE waste_recycling OWNER waste;

# 3. 后端环境
cd server
python -m venv .venv
.\.venv\Scripts\pip.exe install -e .[dev]
copy ..\.env.example ..\.env   # 然后编辑 .env（见下表；ADMIN_TOKEN 必须改成强随机值）
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe scripts\seed_categories.py --with-demo-prices

# 4. 管理端构建（VITE_ADMIN_TOKEN 须与服务端 .env 的 ADMIN_TOKEN 一致）
cd ..\admin
npm install
# PowerShell 临时注入令牌构建；也可以建 admin/.env.production 写 VITE_ADMIN_TOKEN=xxx
$env:VITE_ADMIN_TOKEN="<强随机令牌>"; npm run build

# 5. 管理端静态托管（二选一）
#    a) nginx for Windows：root 指向 admin/dist，反代 /api → 127.0.0.1:8000
#    b) 免装 nginx：npx serve -s admin/dist -l 5173（/api 代理不可用，管理端需同源部署在 8000——见注意事项）
#    推荐 a)；b) 仅限临时演示

# 6. 后端常驻：任务计划程序「开机自启」任务
#    操作: C:\Work\Waste-Recycling\server\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
#    起始于: C:\Work\Waste-Recycling\server ；输出重定向到 C:\Work\Waste-Recycling\logs\uvicorn.log
#    （可选）用 NSSM 注册为 Windows 服务：nssm install waste-recycling "<python.exe路径>" "-m uvicorn app.main:app --host 0.0.0.0 --port 8000"

# 7. 小程序：微信开发者工具导入 miniprogram/，config.js BASE_URL 改 http://<机器IP>:8000
#    体验版/正式版上传前确认 appid；开发阶段资质事务不在代码范围
```

升级（日常发版）：

```powershell
cd C:\Work\Waste-Recycling
git pull
cd server; .\.venv\Scripts\alembic.exe upgrade head          # 迁移先行
cd ..\admin; npm run build                                   # 令牌未变则无需重设环境变量
# 重启 uvicorn（任务计划程序里结束任务再运行，或 nssm restart waste-recycling）
```

## Environment Variables

服务端 `.env`（位于仓库根；`server/app/config.py` 读取，**不得提交真实密钥**）：

| 变量 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `DATABASE_URL` | 是 | 无（缺失即报错） | `postgresql+psycopg://waste:waste@localhost:5432/waste_recycling` |
| `ADMIN_TOKEN` | 是 | 空（→ 管理接口 503） | 管理端写接口令牌，**生产必须强随机**；`dev-admin-token` 仅限本机 |
| `CORS_ORIGINS` | 生产是 | `http://localhost:5173` | 逗号分隔；生产至少含管理端来源（如 `http://192.168.1.10`） |
| `WECHAT_APPID` / `WECHAT_SECRET` | 否（真登录必填） | 空 | 小程序真实登录 code2session 凭据；不配则 `POST /api/auth/login` 返回 503（0.13.0） |
| `MINIMAX_API_KEY` / `MINIMAX_BASE_URL` | 否 | 空 | 问一问主用供应商（token 套餐）；与 DeepSeek 任一配置即接入 LLM，两家全空走规则引擎兜底（0.13.0） |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` | 否 | 空 / 空（建议 `https://api.deepseek.com/v1`） | 备用容灾供应商（纯 API 按量）；主用故障自动降级（0.13.0） |
| `MOCK_LOGIN_ENABLED` | 否 | `true` | `mock-` 前缀身份闸；上线前设 `false` 关闭 mock 登录（0.13.0） |

> **0.13.0 升级迁移**：`OPENAI_*` 旧变量已移除。原按部署文档只配 `OPENAI_*` 的站点，升级后问答会静默退回规则引擎——迁移：原 DeepSeek 单家配置改填 `DEEPSEEK_API_KEY`/`DEEPSEEK_BASE_URL`；模型名不再写死在配置，站长在管理端「设置 → 问一问引擎」从官方接口选（留空 = 各家默认最新）。

管理端构建期变量：`VITE_ADMIN_TOKEN`（必须与 `ADMIN_TOKEN` 一致，构建时注入 `admin/src/api/http.ts`）。

## Rollback

1. 应用回退：`git checkout <上一个 tag/commit>` → 按升级步骤重跑（alembic 只 downgrade 有防护的迁移）。
2. 迁移回退：`cd server && .\.venv\Scripts\alembic.exe downgrade -1`。**注意**：`2f3002b828c2`（inventory_flows 加列）downgrade 有防护——存在 `weight IS NULL` 行时拒绝执行，不静默破坏按件入库数据；遇到拒绝先导出/清理再降级。
3. 配置回退：改 `.env` 前先 `copy .env .env.bak`；令牌轮换 = 改 `.env` + 重建 admin 构建产物。
4. 数据回退：见 `OPERATIONS.md` 的备份恢复（`pg_restore`）。

## Known Deployment Files

- `docker-compose.yml`：仅 Linux/db 参考，Windows 单机不用
- `scripts/verify-orders.sh`：全链路验收（Git Bash + PG 在线，自起 8010 端口，不碰 8000）
- 任务计划程序 / NSSM：uvicorn 常驻载体（非仓库文件，步骤见 Deploy Steps）

## When To Update This File

Update this file when:

- Deploy commands, target environments, hosting, env vars, migrations, or rollback steps change.
- A release exposes a new manual step or operational dependency.
