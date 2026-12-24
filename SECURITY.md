# Security

## Sensitive Areas

- Authentication and authorization.
- User data and private files.
- Secrets, API keys, tokens, and environment files.
- Database migrations and destructive operations.
- File upload/download and path handling.
- External integrations and callbacks.

## Rules

- Do not commit real secrets.
- Do not weaken authentication, authorization, or validation without explicit task scope.
- Treat database migrations, data deletion, payment, permission, and deployment changes as high risk.
- Add or identify security-relevant tests for auth, permission, file, and integration changes.
- 管理端口令与令牌：`ADMIN_PASSWORD` 与 `ADMIN_TOKEN` 独立配置强随机值（未设 `ADMIN_PASSWORD` 时密码回退 `ADMIN_TOKEN`）；密码会话 token 依赖 `SESSION_SECRET` 签名（TTL 默认 12h），未配置 `SESSION_SECRET` 时登录接口拒绝签发（503）而不发弱凭证；轮换 `SESSION_SECRET` 可立即吊销全部管理端与用户端会话。管理端 token 不得混入用户身份（`get_current_user` 拒绝 `sub="admin"`）。
- 自助改密码与版本吊销（0.27.0）：站长可在管理端「设置 → 账号安全」自助改密（`POST /api/admin/auth/change-password`，需有效会话、原密码校验、IP 限流、新密码 ≥8 位且无首尾空白且不与旧密码相同）；哈希以 PBKDF2-SHA256（200,000 次迭代）存 `site_settings.admin_password_hash`，一旦非空优先于 `.env` `ADMIN_PASSWORD`；每次改密 `admin_pwd_ver` 自增，会话 `sub` 写为 `admin:v{N}`，`require_admin` 逐请求比对版本使旧 token 立即 401 失效；静态 `ADMIN_TOKEN` 通道与 `get_current_user` 对 `admin` / `admin:` 前缀 subject 的拦截保持不变。
- 管理端前端会话与零内嵌令牌（0.24.0 起）：前端产物不得包含任何固定管理令牌（禁止重新引入 `VITE_ADMIN_TOKEN`）；密码登录会话 token 只写入 `sessionStorage`（键 `admin_session`，随标签页关闭销毁，禁止写入 `localStorage` 或 cookie 明文可读区），请求拦截器按请求附带 `X-Admin-Token`；导出 CSV 等文件下载同样必须走带鉴权头的 axios blob 请求，禁止拼无鉴权裸 URL 直链。改动 `ADMIN_PASSWORD` 后建议同步轮换 `SESSION_SECRET` 以吊销所有已签发会话。局域网纯 HTTP 部署无 TLS 保护，生产正式环境应优先内网反代 HTTPS 或限制可信内网网段访问。
- 赊账与订阅消息（0.25.0）：还款接口与欠款导出必须挂在管理端 `require_admin` 之下，欠款 `customer_key` 由服务端按订单用户或手机号归集，客户端不可越权查看他人 `/api/credits/mine`；还款防超还与防重依赖事务内 advisory lock 与幂等键。订阅授权上报 `POST /api/notify/subscribe` 只接受服务端 `.env` 已配置模板 ID 集合内的 `accept` 结果（客户端无法刷未配置模板额度）；AppSecret 仅放 `.env` 且严禁写入日志或 HTTP detail；订阅消息发送在订单主事务外执行，网络失败或 43101 只记 `notification_logs` 不回滚结算或改期。
- 上游报错与隐私：微信/LLM 上游返回的原始 `errmsg` 只可用于内部诊断，不得拼进面向用户的 HTTP `detail`；列表与摘要中的手机号展示按既有脱敏规则处理。

## When To Update This File

Update this file when:

- Auth, permission, privacy, secret handling, path handling, or destructive operations change.
- A security-relevant incident, regression, or prevention rule is discovered.
- A new external integration changes the trust boundary.

## Incident Response

1. Preserve logs and reproduction steps.
2. Rotate affected secrets if needed.
3. Patch with a regression test or documented manual verification.
4. Update this file or `OPERATIONS.md` if a repeatable prevention rule is learned.
