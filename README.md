# 废品回收站数字化系统

家庭自营废品回收站（上门回收 + 到店交投）的四端系统：小程序用户端、Web 管理端、FastAPI 后端、内嵌 Agent（OpenAI 兼容接口，默认 DeepSeek）。

## 目录结构

| 目录 | 说明 |
|------|------|
| `server/` | FastAPI + SQLAlchemy 2 + Alembic + psycopg |
| `admin/` | Vue3 + Vite 5 + Element Plus 管理端 |
| `miniprogram/` | 微信原生小程序（用户端） |
| `design-demos/` | 高保真原型（单文件可离线打开） |
| `docs/` | 设计文档、实现计划 |

## 启动速查（本地开发，禁止 Docker）

前置：本机 PostgreSQL 16 已启动且存在 `waste` 角色 / `waste_recycling` 库（`pg_ctl start -D <data目录>`），Python 3.10+。

```bash
# 后端（server/，依赖已装在 server/.venv）
cd server && ./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000

# 管理端（admin/）
cd admin && npm run dev        # http://localhost:5173，/api 代理到 8000

# 小程序：微信开发者工具导入 miniprogram/（appid: touristappid，已关 urlCheck）

# 测试
cd server && ./.venv/Scripts/python.exe -m pytest -v
cd admin && npm test
node miniprogram/scripts/check-structure.mjs

# 数据库迁移
cd server && ./.venv/Scripts/alembic.exe upgrade head
```

配置：复制 `.env.example` 为 `.env`（`DATABASE_URL` 已给本地默认值）；Agent 的 `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `OPENAI_MODEL` 留空即未配置。

## 文档

| 文件 | 内容 |
|---|---|
| `PRODUCT_SPEC.md` | 产品范围、双主流程、V2 非目标 |
| `DEPLOYMENT.md` | 店里 Windows 单机部署步骤、环境变量、回滚 |
| `OPERATIONS.md` | 健康检查、常见事故、备份恢复 |
| `TESTING.md` | 全部验证命令与最小验证矩阵 |
| `CHANGELOG.md` | 版本级变更记录（0.2.0 → 0.9.1） |
