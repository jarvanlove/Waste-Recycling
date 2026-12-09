import io

p = 'scripts/verify-orders.sh'
s = io.open(p, encoding='utf-8').read()

# 1) 删除独立幂等段（从标记行到结算幂等段标记之前）
start = s.index('\n# 卖货幂等回环（0.15.0）')
end = s.index('# 结算幂等回环（0.11.0）')
s = s[:start] + '\n' + s[end:]

# 2) 出库块首单即带幂等键（键随轮次唯一，重试复用同键）
old = 'printf \'%s\' "{\\"amount\\":\\"50.00\\",\\"memo\\":\\"验收出库 ${OUT_MARK}\\",\\"method\\":\\"cash\\",\\"category_id\\":$CID,\\"weight\\":\\"0.50\\"}" > "$OUT_JSON"'
new = '''SALE_IDEM_KEY="verify-sale-idem-$(date +%s)"
export SALE_IDEM_KEY OUT_MARK BEFORE
printf '%s' "{\\"amount\\":\\"50.00\\",\\"memo\\":\\"验收出库 ${OUT_MARK}\\",\\"method\\":\\"cash\\",\\"category_id\\":$CID,\\"weight\\":\\"0.50\\",\\"idempotency_key\\":\\"$SALE_IDEM_KEY\\"}" > "$OUT_JSON"'''
assert s.count(old) == 1
s = s.replace(old, new)

# 3) 首单响应落盘给后续断言用（msys /tmp 对 Windows python 不可见，改经环境变量传递）
old2 = 'curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$OUT_JSON" | grep -q "\\"memo\\":\\"验收出库 ${OUT_MARK}\\""\nrm -f "$OUT_JSON"\nexport OUT_MARK BEFORE'
new2 = '''OUT_RESP=$(curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$OUT_JSON")
grep -q "\\"memo\\":\\"验收出库 ${OUT_MARK}\\"" <<< "$OUT_RESP"
rm -f "$OUT_JSON"
export OUT_RESP'''
assert s.count(old2) == 1
s = s.replace(old2, new2)

# 4) 出库块尾部加同键重试断言（在超卖 422 检查之前）
anchor = '''OVER_JSON=$(mktemp)
printf '%s' "{\\"amount\\":\\"1.00\\",\\"memo\\":\\"验收超卖\\",\\"method\\":\\"cash\\",\\"category_id\\":$CID,\\"weight\\":\\"999999\\"}" > "$OVER_JSON"'''
assert s.count(anchor) == 1
retry = '''# 0.15.0：同键重试必须重放原回执——同一 sale id、结余不双减、出库流水挂 sale_id
RETRY_JSON=$(mktemp)
printf '%s' "{\\"amount\\":\\"50.00\\",\\"memo\\":\\"验收出库 ${OUT_MARK}\\",\\"method\\":\\"cash\\",\\"category_id\\":$CID,\\"weight\\":\\"0.50\\",\\"idempotency_key\\":\\"$SALE_IDEM_KEY\\"}" > "$RETRY_JSON"
RETRY_RESP=$(curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$RETRY_JSON")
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
'''
s = s.replace(anchor, retry + anchor)

io.open(p, 'w', encoding='utf-8', newline='').write(s)
print('verify segment folded')
