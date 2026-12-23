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
