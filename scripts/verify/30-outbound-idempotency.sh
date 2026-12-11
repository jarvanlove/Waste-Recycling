# 卖货出库扣减 + 0.18.0 库存筛选 + 0.15.0 卖货同键重放 + 0.11.0 结算幂等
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

