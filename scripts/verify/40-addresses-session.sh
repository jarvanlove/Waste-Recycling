# 地址簿回环 + 裸 X-Openid/伪造 Bearer 401 + 现场签发 Bearer 端到端走单
# 地址簿回环（中文 body 走文件；每轮唯一标记防止旧记录冒充成功）
ADDR_MARK="回环$(date +%s)"
ADDR_JSON=$(mktemp)
printf '%s' "{\"tag\":\"验收\",\"text\":\"青山区 验收路 ${ADDR_MARK} 号\",\"contact\":\"验收员 · 13000000000\"}" > "$ADDR_JSON"
AID=$(curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" -H "Content-Type: application/json" --data-binary @"$ADDR_JSON" "$BASE/api/addresses" \
  | "$PY" -c "import sys,json;print(json.load(sys.stdin)['id'])")
rm -f "$ADDR_JSON"
export ADDR_MARK
curl -s -H "Authorization: Bearer mock-verify-smoke-user" "$BASE/api/addresses" | "$PY" -c "
import os, sys, json
mark = os.environ['ADDR_MARK']
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))  # Windows stdin 默认 GBK，须显式 UTF-8
hit = [a for a in body['items'] if mark in a['text']]
assert hit and hit[0]['tag'] == '验收', '本轮新增地址必须出现在列表'
"
curl -s -X DELETE -H "Authorization: Bearer mock-verify-smoke-user" "$BASE/api/addresses/$AID" | grep -q '"ok":true'
# 删除后 404；无 openid 401
test "$(curl -s -o /dev/null -w '%{http_code}' -X DELETE -H 'Authorization: Bearer mock-verify-smoke-user' "$BASE/api/addresses/$AID")" = "404"
test "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/addresses")" = "401"
# 0.14.0（V2 会话凭证加固）：裸 openid 直传已移除——伪造/无凭证一律 401
test "$(curl -s -o /dev/null -w '%{http_code}' -H 'X-Openid: verify-smoke-user' "$BASE/api/addresses")" = "401"
test "$(curl -s -o /dev/null -w '%{http_code}' -H 'Authorization: Bearer forged-token-not-mock' "$BASE/api/addresses")" = "401"
# Bearer 正通道端到端：现场签发合法 token，取今日价目首个按重品类，完整走一单（下单→mine→取消）
BEARER_TOKEN=$(cd "$ROOT/server" && ./.venv/Scripts/python.exe -c "from app.session_token import issue_token; print(issue_token('verify-token-user', 'verify-session-secret'))")
B_CID=$(curl -s "$BASE/api/prices/today" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
for it in body['items']:
    if it['pricing_type'] == 'weight':
        print(it['category_id']); raise SystemExit
raise SystemExit('今日价目无按重品类')
")
BOID=$(curl -s -X POST -H "Authorization: Bearer $BEARER_TOKEN" -H 'Content-Type: application/json' "$BASE/api/orders" \
  -d "{\"type\":\"dropoff\",\"items\":[{\"category_id\":$B_CID,\"weight\":\"1.00\"}]}" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
print(body['id'])
")
# 0.14.0 修复轮：mine 命中必须按数值精确比对——子串 grep 会把 id:42 误配进 id:420
curl -s -H "Authorization: Bearer $BEARER_TOKEN" "$BASE/api/orders/mine" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
ids = [o['id'] for o in body['items']]
assert $BOID in ids, f'本轮下单 id={$BOID} 必须出现在 mine（实际 {ids}）'
"
curl -s -X POST -H "Authorization: Bearer $BEARER_TOKEN" "$BASE/api/orders/$BOID/cancel" | grep -q '"status":"cancelled"'
# settled_at 随结算出现在订单详情（我的页结算记录依赖）
curl -s -H "Authorization: Bearer mock-verify-smoke-user" "$BASE/api/orders/$OID2" | grep -q '"settled_at":"20'

# 0.22.0 管理端密码登录双通道：密码换会话 token → 可访问管理端接口；伪造 token / 错密码拒绝
ATOK=$(curl -s -X POST -H 'Content-Type: application/json' "$BASE/api/admin/auth/login" \
  -d "{\"password\":\"$ADMIN_TOKEN\"}" | "$PY" -c "import sys,json;print(json.load(sys.stdin)['token'])")
test "$(curl -s -o /dev/null -w '%{http_code}' -H "X-Admin-Token: $ATOK" "$BASE/api/admin/orders/board")" = "200"
test "$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $ATOK" "$BASE/api/admin/orders/board")" = "200"
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' "$BASE/api/admin/auth/login" -d '{"password":"wrong-password-9x"}')" = "401"
test "$(curl -s -o /dev/null -w '%{http_code}' -H 'X-Admin-Token: forged-admin-session' "$BASE/api/admin/orders/board")" = "401"
