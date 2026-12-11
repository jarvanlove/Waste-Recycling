# 下单/取消/越权、管理端看板接单结算、到店散客开单（产出 CID/OID/AH/OID2/WALKIN_NO）
# 下单 → 我的订单 → 详情 → 取消 回环
CID=$(curl -s "$BASE/api/prices/today" | "$PY" -c "import sys,json;items=json.load(sys.stdin)['items'];print(next(i['category_id'] for i in items if i['pricing_type']=='weight'))")
OID=$(curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" -H "Content-Type: application/json" "$BASE/api/orders" \
  -d "{\"type\":\"dropoff\",\"items\":[{\"category_id\":$CID,\"weight\":\"2.5\"}]}" \
  | "$PY" -c "import sys,json;b=json.load(sys.stdin);assert b['status']=='pending' and b['order_no'].startswith('R');print(b['id'])")
curl -s -H "Authorization: Bearer mock-verify-smoke-user" "$BASE/api/orders/mine" | grep -q "\"id\":$OID"
curl -s -H "Authorization: Bearer mock-verify-smoke-user" "$BASE/api/orders/$OID" | grep -q '"weight":"2.50"'
curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" "$BASE/api/orders/$OID/cancel" | grep -q '"status":"cancelled"'
# 无 openid 401；他人详情 404
test "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/orders/mine")" = "401"
test "$(curl -s -o /dev/null -w '%{http_code}' -H 'Authorization: Bearer mock-verify-other-user' "$BASE/api/orders/$OID")" = "404"

# 管理端看板/结算回环
AH="X-Admin-Token: dev-admin-token"
test "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/admin/orders/board")" = "401"
OID2=$(curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" -H "Content-Type: application/json" "$BASE/api/orders" \
  -d "{\"type\":\"dropoff\",\"items\":[{\"category_id\":$CID,\"weight\":\"3\"}]}" \
  | "$PY" -c "import sys,json;print(json.load(sys.stdin)['id'])")
curl -s -H "$AH" "$BASE/api/admin/orders/board" | grep -q "\"id\":$OID2"
curl -s -X POST -H "$AH" "$BASE/api/admin/orders/$OID2/accept" | grep -q '"status":"accepted"'
curl -s -X POST -H "$AH" -H "Content-Type: application/json" "$BASE/api/settlements" \
  -d "{\"order_id\":$OID2,\"items\":[{\"category_id\":$CID,\"weight\":\"2.8\"}],\"method\":\"cash\"}" | grep -q '"amount"'
curl -s -H "Authorization: Bearer mock-verify-smoke-user" "$BASE/api/orders/$OID2" | grep -q '"settled_amount"'
# 到店散客开单 + 今日摘要（order_no 留给库存回环复用，不重复开单）
WALKIN_NO=$(curl -s -X POST -H "$AH" -H "Content-Type: application/json" "$BASE/api/settlements" \
  -d "{\"items\":[{\"category_id\":$CID,\"weight\":\"1.5\"}],\"method\":\"wechat_transfer\"}" \
  | "$PY" -c "import sys,json;no=json.load(sys.stdin)['order_no'];assert no.startswith('R');print(no)")
curl -s -H "$AH" "$BASE/api/settlements/today" | grep -q '"count"'

