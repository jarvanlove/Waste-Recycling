# Deployment

## Environments

| 环境 | 机器 | 说明 |
|---|---|---|
| Local development | 开发机（Windows） | 本仓库默认形态；PostgreSQL 本机 `pg_ctl` 直启，**禁止 Docker** |
| Production | 店里一台 Windows 电脑常开 | 与开发同形态（原生服务），仅配置不同；无 staging |

生产拓扑（单机）：PostgreSQL 16（5432，`pg_ctl` 常驻）→ uvicorn（8000）→ 管理端 `vite build` 产物静态托管（80 或 5173）→ 小程序经局域网访问 `http://<机器IP>:8000`（`miniprogram/config.js BASE_URL`）。

> **HTTPS 前置（0.14.0 修复轮，对抗审查 high 共识）**：0.14.0 起登录回执与 `Authorization: Bearer` 携带可复用的 7 天会话凭证，**真实登录部署必须终结于 HTTPS**（局域网建议经反向代理签内网 CA 或用证书；小程序正式版 request 合法域名校验本就只接受 HTTPS）。开发期 DevTools「不校验合法域名」下的 HTTP 仅限 mock 开发路径。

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

# 4. 管理端构建（0.24.0 起纯静态构建，不注入任何令牌；站长在页面输入 ADMIN_PASSWORD 登录）
cd ..\admin
npm install
npm run build

# 5. 管理端静态托管（二选一）
#    a) nginx for Windows：root 指向 admin/dist，反代 /api → 127.0.0.1:8000
#    b) 免装 nginx：npx serve -s admin/dist -l 5173（/api 代理不可用，管理端需同源部署在 8000——见注意事项）
#    推荐 a)；b) 仅限临时演示

# 6. 后端常驻：任务计划程序「开机自启」任务
#    操作: C:\Work\Waste-Recycling\server\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
#    起始于: C:\Work\Waste-Recycling\server ；输出重定向到 C:\Work\Waste-Recycling\logs\uvicorn.log
#    （可选）用 NSSM 注册为 Windows 服务：nssm install waste-recycling "<python.exe路径>" "-m uvicorn app.main:app --host 0.0.0.0 --port 8000"

# 7. 每日备份：注册任务计划程序（模板见 OPERATIONS.md「Data and Backup」，支持 -WhatIf 预演）
#    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Work\Waste-Recycling\scripts\db\backup-postgres.ps1" -PgBinDir "C:\Program Files\PostgreSQL\16\bin" -BackupDir "C:\Work\backups\waste-recycling" -Keep 30 -DeploymentId "development"

# 8. 小程序：微信开发者工具导入 miniprogram/，config.js BASE_URL 改 http://<机器IP>:8000
#    体验版/正式版上传前确认 appid；开发阶段资质事务不在代码范围
```

升级（日常发版）：

```powershell
cd C:\Work\Waste-Recycling
git pull
cd server; .\.venv\Scripts\alembic.exe upgrade head          # 迁移先行
cd ..\admin; npm run build                                   # 前端无内置令牌，改密码无需重设前端环境变量
# 重启 uvicorn（任务计划程序里结束任务再运行，或 nssm restart waste-recycling）
```

## Environment Variables

服务端 `.env`（位于仓库根；`server/app/config.py` 读取，**不得提交真实密钥**）：

| 变量 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `DATABASE_URL` | 是 | 无（缺失即报错） | `postgresql+psycopg://waste:waste@localhost:5432/waste_recycling` |
| `ADMIN_TOKEN` | 是 | 空（→ 管理接口 503） | 管理端静态兼容令牌（`X-Admin-Token` 头），**生产必须强随机**；`dev-admin-token` 仅限本机；0.22.0 起密码未单设时也作密码回退 |
| `ADMIN_PASSWORD` | 生产必填（开发可回退） | 空（回退 `ADMIN_TOKEN`） | 管理端登录页口令（0.24.0 起登录页正式启用），登录后换 12h 会话 token；生产应单设为强口令，不与供脚本兼容的静态 `ADMIN_TOKEN` 混用 |
| `ADMIN_SESSION_TTL_SECONDS` | 否 | `43200`（12h） | 管理端密码登录签发的会话 token 有效期 |
| `CORS_ORIGINS` | 生产是 | `http://localhost:5173` | 逗号分隔；生产至少含管理端来源（如 `http://192.168.1.10`） |
| `WECHAT_APPID` / `WECHAT_SECRET` | 否（真登录必填） | 空 | 小程序真实登录 code2session 凭据；不配则 `POST /api/auth/login` 返回 503（0.13.0）；`WECHAT_SECRET` 只放 `.env`，严禁写入仓库或前端 |
| `WECHAT_TPL_ACCEPT` / `WECHAT_TPL_RESLOT` / `WECHAT_TPL_DONE` | 否（订阅通知必填） | 空（跳过发送，前端不显示「开启提醒」） | 0.25.0 微信订阅消息模板 ID（接单/改期/结算完成），模板须含关键词 `thing1`（≤20字）、`character_string2`（≤32字符）、`thing3`（≤20字）；填写后重启 uvicorn 生效，非空 ID 经 `/api/site` 下发，额度由用户点击授权累计 |
| `MINIMAX_API_KEY` / `MINIMAX_BASE_URL` | 否 | 空 | 问一问主用供应商（token 套餐）；与 DeepSeek 任一配置即接入 LLM，两家全空走规则引擎兜底（0.13.0） |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` | 否 | 空 / 空（建议 `https://api.deepseek.com/v1`） | 备用容灾供应商（纯 API 按量）；主用故障自动降级（0.13.0） |
| `MOCK_LOGIN_ENABLED` | 否 | **`false`**（0.14.0 修复轮起） | `mock-` 前缀免验签直通关；**仅开发 .env 显式置 `true`**（DevTools/预览托架），生产必须 `false` 或删除——默认关闭防漏配开旁路 |
| `SESSION_SECRET` | 生产是 | 空（登录/Bearer 端点 503） | 会话凭证 HMAC 签名密钥（0.14.0，V2 加固）；**轮换 = 改值 + 重启 uvicorn，全量用户与管理端会话立即作废**（泄露应急吊销手段）；0.22.0 起管理端密码登录同样强制要求它非空，否则 503；生产用 `python -c "import secrets;print(secrets.token_hex(32))"` 生成 |
| `SESSION_TTL_SECONDS` | 否 | `604800`（7 天） | 会话凭证有效期；过期 401，客户端自动重登 |

> **0.27.0 升级说明**：上线前执行 `alembic upgrade head`（head `d7f1a2b3c4d5`）。站长在「设置 → 账号安全」修改登录密码后，数据库 `site_settings.admin_password_hash` 优先生效（`.env` 的 `ADMIN_PASSWORD` 不再生效，无需重启），改密立即使所有已签发的密码会话 token 失效并跳回登录页；静态 `ADMIN_TOKEN` 不受影响，继续供服务器侧脚本使用。应急重置为 env 口令：将 `admin_password_hash` 置 `''`、`admin_pwd_ver` 置 0（可用 SQL `UPDATE site_settings SET admin_password_hash='', admin_pwd_ver=0 WHERE id=1;`）后重启 uvicorn。

> **0.25.0 升级说明**：上线前执行 `alembic upgrade head`（head 为 `c9e1f2a3b4c5`，新增 `mixed_batch_sorts` 表；迁移自带「混装暂存」系统品类与种子保护）。如本地 `.env` 尚未单独设置 `ADMIN_PASSWORD`，管理端登录密码默认回退为 `ADMIN_TOKEN`，建议显式配置强口令。
>
> **0.13.0 升级迁移**：`OPENAI_*` 旧变量已移除。原按部署文档只配 `OPENAI_*` 的站点，升级后问答会静默退回规则引擎——迁移：原 DeepSeek 单家配置改填 `DEEPSEEK_API_KEY`/`DEEPSEEK_BASE_URL`；模型名不再写死在配置，站长在管理端「设置 → 问一问引擎」从官方接口选（留空 = 各家默认最新）。

> **0.14.0 升级迁移（V2 会话凭证）**：裸 `X-Openid` 直传头已移除，受保护端点只认 `Authorization: Bearer <token>`（登录回执签发，7 天有效）。`SESSION_SECRET` 未配置时登录与 Bearer 端点同返 503（含空白密钥/非正 TTL，且守卫在烧微信 code 之前）。`SESSION_SECRET` 与 `ADMIN_TOKEN` 同级保密，不入库不进日志。
>
> **客户端 ↔ 服务端成对升降级（0.14.0 修复轮，对抗审查 high）**：凭证头格式双向不兼容——
> - 升级顺序：先发小程序新版（仍带旧缓存 openid，请求会 401 自动跳登录页），**再切服务端 0.14.0**；用户重登一次即可。
> - **回滚必须两端一起回退到 0.13 包**：只回服务端时，新客户端只发 `Authorization` 而 V1 服务端只认 `X-Openid`（401）；只回客户端时，V1 客户端重登拿到的 `{openid}` 回执会被新客户端判为「缺 token」拒绝。**仅切 `MOCK_LOGIN_ENABLED=true` 无法救任一向**（新客户端不发 X-Openid 头）。

管理端前端**没有任何构建期令牌变量**（0.24.0 起 `VITE_ADMIN_TOKEN` 已彻底废弃并移除代码支持，无需配置 `admin/.env`）：
- 管理员打开管理端自动跳转 `/login`（`/login?redirect=/原路径`），输入 `.env` 的 `ADMIN_PASSWORD`（未配则回退 `ADMIN_TOKEN`）换取 12h 会话 token，存于当前标签页 `sessionStorage`（键 `admin_session`，关闭标签页即清除）。
- 每次请求由 axios 拦截器附带 `X-Admin-Token: <会话 token>`；收到非登录接口 401（会话过期或密钥轮换）自动清态并跳回 `/login`。侧栏「退出登录」二次确认后清除本地会话回 `/login`。
- `ADMIN_TOKEN` 静态头通道仅保留给 `scripts/verify-orders.sh` 等服务器侧验收脚本与兼容调用，不再打进前端 JS；`SESSION_SECRET` 必须与 `ADMIN_PASSWORD` 同时配置强随机值（`SESSION_SECRET` 为空时密码登录返回 503）。
- 部署来源注意：管理端静态站点需同源反代 `/api`（nginx）或在 `.env` `CORS_ORIGINS` 加入管理端完整来源。局域网纯 `http://192.168.x.x` 非安全上下文下浏览器剪贴板 API 可能受限，前端已自动降级 `execCommand` 并在失败时给出复制提示；有条件建议局域网内也配置内网域名 + HTTPS。

## Rollback

1. 应用回退：`git checkout <上一个 tag/commit>` → 按升级步骤重跑（alembic 只 downgrade 有防护的迁移）。
2. 迁移回退：**先停 uvicorn（停止一切写入）**，再 `cd server && .\.venv\Scripts\alembic.exe downgrade -1`——0.15.0 起 downgrade 会先锁 `sales`/`inventory_flows` 再检查，但停写是回滚前置步骤，不在服务运行中降级。**注意**：`2f3002b828c2`（inventory_flows 加列）downgrade 有防护——存在 `weight IS NULL` 行时拒绝执行，不静默破坏按件入库数据；遇到拒绝先导出/清理再降级。
3. 配置回退：改 `.env` 前先 `copy .env .env.bak`；管理口令轮换 = 改 `.env` 的 `ADMIN_PASSWORD`（若同时换 `SESSION_SECRET` 则所有已登录会话立即失效需重登）+ 重启 uvicorn，前端无需重建。
4. 数据回退：见 `OPERATIONS.md` 的备份恢复（`pg_restore`）。

## Known Deployment Files

- `docker-compose.yml`：仅 Linux/db 参考，Windows 单机不用
- `scripts/verify-orders.sh`（+ `scripts/verify/*.sh`）：全链路验收（Git Bash + PG 在线，自动建删 `waste_recycling_verify_*` 临时库，动态空闲端口 + 站点唯一标记校验实例，不触开发库）
- `scripts/review.sh`：codex CLI 三镜只读对抗审查（默认串行、带超时与敏感文件排除，产物落 gitignored `.reviews/`）
- `scripts/db/backup-postgres.ps1`：PostgreSQL 原子备份与保留策略模板（兼容 PowerShell 5.1 / 7，任务计划程序每日调用，见 OPERATIONS.md）
- 任务计划程序 / NSSM：uvicorn 常驻与每日备份载体（非仓库文件，步骤见 Deploy Steps）

## When To Update This File

Update this file when:

- Deploy commands, target environments, hosting, env vars, migrations, or rollback steps change.
- A release exposes a new manual step or operational dependency.
