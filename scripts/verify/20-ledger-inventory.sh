# 结算自动入库回环 + 卖货登记/流水/0.18.0 台账筛选分页与 CSV 导出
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

