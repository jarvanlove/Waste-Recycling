#!/usr/bin/env bash
# 下单链路全链路验收：需要 PostgreSQL 在线；脚本自起 uvicorn（8010 避开开发端口），结束时回收。
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)" || exit 1
export PATH="/c/Work/application/NodeJs:$PATH"
export PGPASSWORD=waste PGCLIENTENCODING=UTF8
export ADMIN_TOKEN=dev-admin-token
PG_BIN="/c/Work/application/PostgreSQL/16/bin"
PY="$ROOT/server/.venv/Scripts/python.exe"
BASE="http://localhost:8010"

"$PG_BIN/pg_isready.exe" -h 127.0.0.1 -U waste > /dev/null
cd "$ROOT/server"
./.venv/Scripts/alembic.exe current 2>/dev/null | grep -q "(head)"
./.venv/Scripts/python.exe scripts/seed_categories.py --with-demo-prices > /dev/null

# 0.13.0：空值 env 覆盖微信凭据（登录 503 契约 hermetic）；LLM key 保留但引擎置 rule，问答不走外网
# 0.14.0：注入确定性 SESSION_SECRET，使 Bearer 凭证链可在 hermetic 环境正/负向验收
# 0.14.0 修复轮：MOCK_LOGIN_ENABLED/TTL 显式钉值——0.14 起 mock 默认关闭，且不得继承根 .env 本地覆盖
env WECHAT_APPID= WECHAT_SECRET= SESSION_SECRET=verify-session-secret \
  MOCK_LOGIN_ENABLED=true SESSION_TTL_SECONDS=604800 \
  ./.venv/Scripts/python.exe -m uvicorn app.main:app --port 8010 > /tmp/verify-orders-uvicorn.log 2>&1 &
UV_PID=$!
trap 'kill ${UV_PID:-} 2>/dev/null || true' EXIT
for i in $(seq 1 20); do curl -sf "$BASE/health" > /dev/null 2>&1 && break; sleep 0.5; done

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

# 库存回环：结算自动写入库流水 → 聚合与最近入库可查（以本轮唯一 order_no 为锚，脚本对累积库可重复跑）
INV_NO="$WALKIN_NO"
export INV_NO
curl -s -H "$AH" "$BASE/api/inventory" | "$PY" -c "
import os, sys, json
no = os.environ['INV_NO']
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
row = next((i for i in body['items'] if '$CID' == str(i['category_id'])), None)
assert row is not None, '结算品类必须出现在库存聚合'
assert row['total_weight'] != '0.00', '结算品类累计入库不得为 0'
hits = [r for r in body['recent'] if no in (r['note'] or '')]
assert len(hits) == 1 and hits[0]['direction'] == 'in' and hits[0]['weight'] == '1.50', '本轮结算必须产生一条 1.50kg 入库流水'
"
test "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/inventory")" = "401"

# 卖货登记 + 流水账回环（中文 body 走文件避免 Git Bash 参数编码；每轮唯一摘要防止旧记录冒充成功）
SALE_MARK="回环$(date +%s)"
SALE_JSON=$(mktemp)
printf '%s' "{\"amount\":\"1850.00\",\"memo\":\"卖给下游打包站（${SALE_MARK}）\",\"method\":\"wechat_transfer\"}" > "$SALE_JSON"
curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$SALE_JSON" "$BASE/api/sales" | grep -q "\"memo\":\"卖给下游打包站（${SALE_MARK}）\""
rm -f "$SALE_JSON"
export SALE_MARK
curl -s -H "$AH" "$BASE/api/ledger" | "$PY" -c "
import os, sys, json
mark = os.environ['SALE_MARK']
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))  # Windows stdin 默认 GBK，须显式 UTF-8
assert 'today_income' in body and 'week' in body
hit = [r for r in body['rows'] if mark in r['memo']]
assert hit and hit[0]['kind'] == 'income' and hit[0]['amount'] == '1850.00', '本轮卖货必须出现在流水行'
"
test "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/ledger")" = "401"
# 0.18.0：台账 kind 筛选 + 分页 + CSV 导出（BOM / 本轮唯一卖货标记 / 401）
curl -s -H "$AH" "$BASE/api/ledger?kind=income&page=1&page_size=5" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
assert body['total'] >= 1 and len(body['rows']) <= 5, '分页条数与 total 必须返回'
assert all(r['kind'] == 'income' for r in body['rows']), 'kind=income 只返回卖货收入'
"
CSV_TMP=$(mktemp)
test "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/ledger/export.csv")" = "401"
curl -s -H "$AH" "$BASE/api/ledger/export.csv?kind=income" -o "$CSV_TMP"
if ! "$PY" -c "
import os, sys
raw = open(sys.argv[1], 'rb').read()
assert raw.startswith(b'\xef\xbb\xbf'), 'CSV 须带 UTF-8 BOM'
text = raw.decode('utf-8-sig')
assert os.environ['SALE_MARK'] in text and '收入(元)' in text, 'CSV 须含本轮卖货标记与表头'
" "$CSV_TMP"; then
  rm -f "$CSV_TMP"
  exit 1
fi
rm -f "$CSV_TMP"
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "$AH" -H 'Content-Type: application/json' "$BASE/api/sales" -d '{"amount":"0","memo":"x","method":"cash"}')" = "422"

# 卖货出库回环（0.11.0）：挂品类卖货扣减净结余，超结余 422；中文 body 走文件
OUT_MARK="出库回环$(date +%s)"
OUT_JSON=$(mktemp)
SALE_IDEM_KEY="verify-sale-idem-$(date +%s)"
export SALE_IDEM_KEY
printf '%s' "{\"amount\":\"50.00\",\"memo\":\"验收出库 ${OUT_MARK}\",\"method\":\"cash\",\"category_id\":$CID,\"weight\":\"0.50\",\"idempotency_key\":\"$SALE_IDEM_KEY\"}" > "$OUT_JSON"
BEFORE=$(curl -s -H "$AH" "$BASE/api/inventory" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
row = next((i for i in body['items'] if '$CID' == str(i['category_id'])), None)
print(row['total_weight'] if row else '0.00')
")
OUT_RESP=$(curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$OUT_JSON" "$BASE/api/sales")
grep -q "\"memo\":\"验收出库 ${OUT_MARK}\"" <<< "$OUT_RESP"
rm -f "$OUT_JSON"
export OUT_RESP OUT_MARK BEFORE
curl -s -H "$AH" "$BASE/api/inventory" | "$PY" -c "
import os, sys, json
from decimal import Decimal
mark = os.environ['OUT_MARK']
before = Decimal(os.environ['BEFORE'])
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
row = next((i for i in body['items'] if '$CID' == str(i['category_id'])), None)
assert row is not None, '出库后品类仍须在库存聚合中'
assert Decimal(row['total_weight']) == before - Decimal('0.50'), f'净结余须扣减 0.50（{before} → {row[\"total_weight\"]}）'
hit = [r for r in body['recent'] if mark in (r['note'] or '')]
assert len(hit) == 1 and hit[0]['direction'] == 'out' and hit[0]['weight'] == '0.50', '本轮卖货必须产生一条 0.50kg 出库流水'
"
# 0.18.0：库存流水按品类 + 方向筛选（本轮出库流水在累积库首页可见）
curl -s -H "$AH" "$BASE/api/inventory?category_id=$CID&direction=out&page=1&page_size=10" | "$PY" -c "
import os, sys, json
mark = os.environ['OUT_MARK']
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
assert body['recent_total'] >= 1 and body['recent_page_size'] == 10
assert all(r['category_name'] and r['direction'] == 'out' for r in body['recent'])
assert any(mark in (r['note'] or '') for r in body['recent']), '筛选结果须含本轮出库流水'
"

# 0.15.0：同键重试必须重放原回执——同一 sale id、结余不双减、出库流水挂 sale_id
RETRY_JSON=$(mktemp)
printf '%s' "{\"amount\":\"50.00\",\"memo\":\"验收出库 ${OUT_MARK}\",\"method\":\"cash\",\"category_id\":$CID,\"weight\":\"0.50\",\"idempotency_key\":\"$SALE_IDEM_KEY\"}" > "$RETRY_JSON"
RETRY_RESP=$(curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$RETRY_JSON" "$BASE/api/sales")
rm -f "$RETRY_JSON"
export RETRY_RESP
curl -s -H "$AH" "$BASE/api/inventory" | "$PY" -c "
import os, sys, json
from decimal import Decimal
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
row = next((i for i in body['items'] if '$CID' == str(i['category_id'])), None)
before = Decimal(os.environ['BEFORE'])
assert Decimal(row['total_weight']) == before - Decimal('0.50'), '同键重试不得再扣结余（重放不双减）'
first = json.loads(os.environ['OUT_RESP'])
retry = json.loads(os.environ['RETRY_RESP'])
assert retry['id'] == first['id'], '同键重试必须重放原卖货（同一 sale id）'
hit = [r for r in body['recent'] if os.environ['OUT_MARK'] in (r['note'] or '')]
assert len(hit) == 1 and hit[0]['sale_id'] == first['id'], '出库流水必须仅一条且挂 sale_id 对账外键'
"

OVER_JSON=$(mktemp)
printf '%s' "{\"amount\":\"1.00\",\"memo\":\"验收超卖\",\"method\":\"cash\",\"category_id\":$CID,\"weight\":\"999999\"}" > "$OVER_JSON"
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$OVER_JSON" "$BASE/api/sales")" = "422"
rm -f "$OVER_JSON"

# 结算幂等回环（0.11.0）：同 key 重放返回原结算，今日摘要只计一笔；无 key 两次散客仍各建一单
IDEM_KEY="verify-idem-$(date +%s)"
IDEM_JSON=$(mktemp)
printf '%s' "{\"items\":[{\"category_id\":$CID,\"weight\":\"0.10\"}],\"method\":\"cash\",\"idempotency_key\":\"$IDEM_KEY\"}" > "$IDEM_JSON"
S1=$(curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$IDEM_JSON" "$BASE/api/settlements")
S2=$(curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$IDEM_JSON" "$BASE/api/settlements")
rm -f "$IDEM_JSON"
export S1 S2
"$PY" -c "
import os, sys, json
s1 = json.loads(os.environ['S1'])
s2 = json.loads(os.environ['S2'])
assert s1 == s2, f'同 key 重放必须整体返回原结算: {s1} vs {s2}'
assert s1['order_no'].startswith('R'), '散客结算必须有 R 单号'
"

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

# 0.13.0：问答段前置引擎为 rule（确定性、零外网），结束后按全字段快照还原。
# 修复轮 F4：必须快照全部四字段——只存 provider 会把用户已配模型/自动刷新清空；
# 且中断（断言失败退出）会把 rule 留在库里，故恢复逻辑挂进 EXIT trap。
LLM_SNAPSHOT=$(mktemp)
curl -s -H "$AH" "$BASE/api/admin/llm/settings" > "$LLM_SNAPSHOT"
restore_llm() {
  [ -s "$LLM_SNAPSHOT" ] || return 0
  "$PY" -c "
import sys, json
body = json.loads(open(sys.argv[1], encoding='utf-8').read())
print(json.dumps({k: body[k] for k in ('llm_provider', 'llm_primary_model', 'llm_backup_model', 'llm_auto_refresh')}, ensure_ascii=False))
" "$LLM_SNAPSHOT" > "$LLM_SNAPSHOT.restore" 2>/dev/null || return 0
  curl -s -X PUT -H "$AH" -H 'Content-Type: application/json' "$BASE/api/admin/llm/settings" \
    --data-binary @"$LLM_SNAPSHOT.restore" > /dev/null 2>&1 || true
}
trap 'restore_llm; kill ${UV_PID:-} 2>/dev/null || true' EXIT
curl -s -X PUT -H "$AH" -H 'Content-Type: application/json' "$BASE/api/admin/llm/settings" \
  -d '{"llm_provider":"rule","llm_primary_model":"","llm_backup_model":"","llm_auto_refresh":false}' | grep -q '"llm_provider":"rule"'

# 问一问回环（中文 body 走文件；多品类并列 + 按件卡片 + 401 + 超长 422）
ASK_JSON=$(mktemp)
printf '%s' '{"message":"纸板和旧空调多少钱"}' > "$ASK_JSON"
curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" -H "Content-Type: application/json" --data-binary @"$ASK_JSON" "$BASE/api/agent/chat" \
  | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))  # Windows stdin 默认 GBK，须显式 UTF-8
assert '以实际称重日价为准' in body['reply']
assert '\n' in body['reply'], '多品类应并列多行'
"
rm -f "$ASK_JSON"
printf '%s' '{"message":"旧空调多少钱"}' > "$ASK_JSON"
# 0.12.0 审查修复：card.category_id 必须严格等于「旧空调」在当日价目中的 id
# （type() is int 排除 True==1 蒙混；命令替换传参，不用共享临时文件）。card→预填→下单 id 契约钉进 E2E
CARD_CID=$(curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" -H "Content-Type: application/json" --data-binary @"$ASK_JSON" "$BASE/api/agent/chat" \
  | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
card = body.get('card') or {}
cid = card.get('category_id')
assert card.get('quantity') == 1, '按件品类应出数量 1 草稿卡片'
assert type(cid) is int, '卡片 category_id 必须是严格整数（bool 不接受）'
print(cid)
")
curl -s "$BASE/api/prices/today" | "$PY" -c "
import sys, json
items = json.loads(sys.stdin.buffer.read().decode('utf-8'))['items']  # Windows stdin 默认 GBK，须显式 UTF-8
ac = [i for i in items if i['category_name'] == '旧空调']
assert len(ac) == 1, '价目中旧空调应唯一（同名 422 约束）'
assert $CARD_CID == ac[0]['category_id'], '卡片 category_id 必须等于所问品类的价目 id'
"
rm -f "$ASK_JSON"
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' "$BASE/api/agent/chat" -d '{"message":"x"}')" = "401"
LONG_MSG=$(printf 'x%.0s' $(seq 1 201))
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Authorization: Bearer mock-verify-smoke-user' -H 'Content-Type: application/json' "$BASE/api/agent/chat" -d "{\"message\":\"$LONG_MSG\"}")" = "422"

# 登录与问一问引擎回环（0.13.0；微信凭据已清空 → 登录 503 契约 hermetic；引擎前置 rule → 问答零外网）
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' "$BASE/api/auth/login" -d '{"code":"x"}')" = "503"
curl -s -H "$AH" "$BASE/api/admin/llm/settings" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))  # Windows stdin 默认 GBK，须显式 UTF-8
assert body['llm_provider'] == 'rule', '问答段前置 rule 引擎'
assert type(body['llm_auto_refresh']) is bool and body['llm_auto_refresh'] is False, '布尔严格类型'
assert body['minimax_configured'] is True and body['deepseek_configured'] is True, '.env 双 key 在场'
assert 'sk-' not in json.dumps(body), 'key 绝不外泄'
"
# 非法 provider 422（QUERY pattern 校验）
test "$(curl -s -o /dev/null -w '%{http_code}' -H "$AH" "$BASE/api/admin/llm/models?provider=openai")" = "422"
# rule 模式问答必须走规则引擎（150 为种子旧空调价）
ASK_JSON=$(mktemp)
printf '%s' '{"message":"旧空调多少钱"}' > "$ASK_JSON"
curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" -H "Content-Type: application/json" --data-binary @"$ASK_JSON" "$BASE/api/agent/chat"   | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
assert '150' in body['reply'], 'rule 模式必须走规则引擎报价'
"
rm -f "$ASK_JSON"
# 0.17.0：rule 模式查单（本人最新已结算单 OID2）+ 越权隔离 + 域外金价引导（中文走文件 + UTF-8 stdin）
ORDER_NO2=$(curl -s -H "Authorization: Bearer mock-verify-smoke-user" "$BASE/api/orders/$OID2" | "$PY" -c "import sys,json;print(json.load(sys.stdin)['order_no'])")
ASK_JSON=$(mktemp)
printf '%s' '{"message":"我的单到哪了"}' > "$ASK_JSON"
curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" -H "Content-Type: application/json" --data-binary @"$ASK_JSON" "$BASE/api/agent/chat" \
  | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
assert '$ORDER_NO2' in body['reply'] and '已完成' in body['reply'], '本人查单应返回最新单状态'
assert body['card'] is None
"
printf '%s' '{"message":"上次结算多少钱"}' > "$ASK_JSON"
curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" -H "Content-Type: application/json" --data-binary @"$ASK_JSON" "$BASE/api/agent/chat" \
  | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
assert '$ORDER_NO2' in body['reply'] and '实际结算' in body['reply'], '上次结算应报最近已结算单与实付金额'
"
printf '%s' "{\"message\":\"单号 $ORDER_NO2 好了吗\"}" > "$ASK_JSON"
curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" -H "Content-Type: application/json" --data-binary @"$ASK_JSON" "$BASE/api/agent/chat" \
  | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
assert '$ORDER_NO2' in body['reply'] and '已完成' in body['reply'], '本人按单号查应返回该单状态'
"
curl -s -X POST -H "Authorization: Bearer mock-verify-other-user" -H "Content-Type: application/json" --data-binary @"$ASK_JSON" "$BASE/api/agent/chat" \
  | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
assert '没查到单号' in body['reply'] and '已完成' not in body['reply'] and '实际结算' not in body['reply'], '他人单号不得泄漏订单状态与金额'
"
printf '%s' '{"message":"今日金价多少"}' > "$ASK_JSON"
curl -s -X POST -H "Authorization: Bearer mock-verify-smoke-user" -H "Content-Type: application/json" --data-binary @"$ASK_JSON" "$BASE/api/agent/chat" \
  | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
assert '只熟悉本站的回收价' in body['reply'] and '上门收' in body['reply'], '域外金价应给引导话术而非裸拒'
assert body['card'] is None
"
rm -f "$ASK_JSON"
node "$ROOT/miniprogram/scripts/test-login-page.mjs" | grep -q "OK login"
# 还原问答段前置前的引擎配置：全字段必须与快照一致（F4，含中断路径的 trap 兜底）
restore_llm
curl -s -H "$AH" "$BASE/api/admin/llm/settings" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))  # Windows stdin 默认 GBK，须显式 UTF-8
snap = json.loads(open(sys.argv[1], encoding='utf-8').read())
for k in ('llm_provider', 'llm_primary_model', 'llm_backup_model', 'llm_auto_refresh'):
    assert body[k] == snap[k], f'恢复后 {k} 必须等于快照原值'
" "$LLM_SNAPSHOT"
node "$ROOT/miniprogram/scripts/test-login-page.mjs" | grep -q "OK login"

# 站点信息回环：PUT→GET 回环（中文走文件 + 唯一标记；PUT 401；GET 公开）
SITE_MARK="验收站$(date +%s)"
SITE_JSON=$(mktemp)
printf '%s' "{\"name\":\"${SITE_MARK}\",\"hours\":\"每天 9:00–18:00\",\"addr\":\"验收路 1 号\",\"phone\":\"13000000000\"}" > "$SITE_JSON"
test "$(curl -s -o /dev/null -w '%{http_code}' -X PUT -H 'Content-Type: application/json' --data-binary @"$SITE_JSON" "$BASE/api/site")" = "401"
curl -s -X PUT -H "$AH" -H "Content-Type: application/json" --data-binary @"$SITE_JSON" "$BASE/api/site" | grep -q "\"name\":\"${SITE_MARK}\""
rm -f "$SITE_JSON"
curl -s "$BASE/api/site" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))  # Windows stdin 默认 GBK，须显式 UTF-8
assert '${SITE_MARK}' in body['name'] and body['phone'] == '13000000000', 'GET /api/site 公开且回读 PUT 值'
"
# 回环后恢复默认站点信息：验收不永久改写开发库单例（截图/演示数据不被污染）
SITE_RESTORE=$(mktemp)
printf '%s' '{"name":"昨日仓","hours":"周一至周日 8:30–19:30","addr":"青山区 建设一路 128 号","phone":""}' > "$SITE_RESTORE"
curl -s -X PUT -H "$AH" -H 'Content-Type: application/json' --data-binary @"$SITE_RESTORE" "$BASE/api/site" | grep -q '"phone":""'
rm -f "$SITE_RESTORE"

# 品类回环：建大类→建叶子→改名→定价→改计价方式同步 unit→引用阻塞 422→无引用删除（每轮唯一标记，中文走文件，累积库可重复跑）
CAT_MARK="验收$(date +%s)"
CAT_JSON=$(mktemp)
test "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/categories")" = "401"
printf '%s' "{\"name\":\"${CAT_MARK}大类\"}" > "$CAT_JSON"
PARENT_ID=$(curl -s -X POST -H "$AH" -H 'Content-Type: application/json' --data-binary @"$CAT_JSON" "$BASE/api/categories" \
  | "$PY" -c "import sys,json;print(json.load(sys.stdin)['id'])")
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "$AH" -H 'Content-Type: application/json' --data-binary @"$CAT_JSON" "$BASE/api/categories")" = "422"
printf '%s' "{\"name\":\"${CAT_MARK}叶子\",\"parent_id\":$PARENT_ID,\"pricing_type\":\"weight\"}" > "$CAT_JSON"
LEAF_ID=$(curl -s -X POST -H "$AH" -H 'Content-Type: application/json' --data-binary @"$CAT_JSON" "$BASE/api/categories" \
  | "$PY" -c "import sys,json;print(json.load(sys.stdin)['id'])")
printf '%s' "{\"name\":\"${CAT_MARK}叶子贰\"}" > "$CAT_JSON"
curl -s -X PUT -H "$AH" -H 'Content-Type: application/json' --data-binary @"$CAT_JSON" "$BASE/api/categories/$LEAF_ID" \
  | grep -q "\"name\":\"${CAT_MARK}叶子贰\""
curl -s -X PUT -H "$AH" -H 'Content-Type: application/json' "$BASE/api/prices/today" \
  -d "{\"items\":[{\"category_id\":$LEAF_ID,\"unit_price\":\"2.00\"}]}" > /dev/null
curl -s -X PUT -H "$AH" -H 'Content-Type: application/json' "$BASE/api/categories/$LEAF_ID" \
  -d '{"pricing_type":"unit"}' | grep -q '"pricing_type":"unit"'
curl -s "$BASE/api/prices/today" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
row = next(i for i in body['items'] if i['category_id'] == $LEAF_ID)
assert row['unit'] == '台', '改计价方式后今日价目 unit 应同步为台'
"
curl -s -H "$AH" "$BASE/api/categories" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
row = next(i for i in body['items'] if i['id'] == $LEAF_ID)
assert row['has_refs'] is True, '定价后叶子 has_refs 应为 True'
"
# 大类带子类 422；有价目引用的叶子 422
test "$(curl -s -o /dev/null -w '%{http_code}' -X DELETE -H "$AH" "$BASE/api/categories/$PARENT_ID")" = "422"
test "$(curl -s -o /dev/null -w '%{http_code}' -X DELETE -H "$AH" "$BASE/api/categories/$LEAF_ID")" = "422"
# 无引用叶子可删，删后 404
printf '%s' "{\"name\":\"${CAT_MARK}临时\",\"parent_id\":$PARENT_ID}" > "$CAT_JSON"
LEAF2_ID=$(curl -s -X POST -H "$AH" -H 'Content-Type: application/json' --data-binary @"$CAT_JSON" "$BASE/api/categories" \
  | "$PY" -c "import sys,json;print(json.load(sys.stdin)['id'])")
rm -f "$CAT_JSON"
curl -s -X DELETE -H "$AH" "$BASE/api/categories/$LEAF2_ID" | grep -q '"ok":true'
test "$(curl -s -o /dev/null -w '%{http_code}' -X DELETE -H "$AH" "$BASE/api/categories/$LEAF2_ID")" = "404"
# 本段自清理：422 断言完成后摘除叶子今日价目并删除叶子+大类（API 无价目摘除端点，直接删行；
# 全整数谓词避开 Git Bash 中文编码坑），验收品类不累积进开发库（0.16.0：曾污染小程序首页/下单页）
"$PG_BIN/psql.exe" -h 127.0.0.1 -U waste -d waste_recycling -q \
  -c "delete from price_items where category_id=$LEAF_ID; delete from categories where id in ($LEAF_ID, $PARENT_ID);"
test "$(curl -s -o /dev/null -w '%{http_code}' -X DELETE -H "$AH" "$BASE/api/categories/$LEAF_ID")" = "404"
test "$(curl -s -o /dev/null -w '%{http_code}' -X DELETE -H "$AH" "$BASE/api/categories/$PARENT_ID")" = "404"

# 测试套件
cd "$ROOT/server" && ./.venv/Scripts/python.exe -m pytest 2>&1 | tail -1
cd "$ROOT/admin" && npm test 2>&1 | grep -E "Test Files.*passed"
node "$ROOT/miniprogram/scripts/check-structure.mjs"
node "$ROOT/miniprogram/scripts/test-auth.mjs"
node "$ROOT/miniprogram/scripts/test-group-prices.mjs"
node "$ROOT/miniprogram/scripts/test-home-seq.mjs"
node "$ROOT/miniprogram/scripts/test-order-form.mjs"
node "$ROOT/miniprogram/scripts/test-order-view.mjs"
node "$ROOT/miniprogram/scripts/test-mine-view.mjs"
node "$ROOT/miniprogram/scripts/test-mine-page.mjs"
node "$ROOT/miniprogram/scripts/test-ask-page.mjs"
node "$ROOT/miniprogram/scripts/test-sell-address.mjs"
node "$ROOT/miniprogram/scripts/test-sell-prefill.mjs"
node "$ROOT/miniprogram/scripts/test-site.mjs"

# 外网实弹段（可选）：VERIFY_LLM_LIVE=1 时跑真 code2session 契约与官方模型列表（耗 token，默认跳过）
if [ "${VERIFY_LLM_LIVE:-0}" = "1" ]; then
  ./.venv/Scripts/python.exe -m uvicorn app.main:app --port 8012 > /tmp/verify-live-uvicorn.log 2>&1 &
  LIVE_PID=$!
  trap 'kill ${LIVE_PID:-} ${UV_PID:-} 2>/dev/null || true' EXIT
  for i in $(seq 1 30); do curl -sf "http://localhost:8012/health" > /dev/null 2>&1 && break; sleep 0.5; done
  # 假 code：微信 errcode 40029 → 422（登录端点契约：凭证类错误必须可重试语义）
  test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' "http://localhost:8012/api/auth/login" -d '{"code":"fake-code-0"}')" = "422"
  for P in minimax deepseek; do
    curl -s -H "$AH" "http://localhost:8012/api/admin/llm/models?provider=$P" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
assert isinstance(body['models'], list) and body['models'], '$P 官方模型列表必须非空'
assert all(type(m) is str for m in body['models'])
"
  done
  kill "$LIVE_PID" 2>/dev/null || true
  trap 'kill ${UV_PID:-} 2>/dev/null || true' EXIT
  echo "LIVE SEGMENT PASSED（真微信/真供应商接口）"
fi

echo "ORDERS SLICE VERIFICATION PASSED"
