# 0.25.0：赊账→欠款列表→用户我的欠款→还款销账→台账口径；混装一口价→拆包→库存守恒；通知 hermetic skipped
CM_MARK="$(date +%s)_$$"
CM_PHONE="139$(printf '%08d' $(( $(date +%s) % 100000000 )))"
CM_KEY="verify-cm-${CM_MARK}"
CM_JSON=$(mktemp)

# 1) 散客赊账 + 抹零（20.00 抹到 18.50）
printf '%s' "{\"items\":[{\"category_id\":$CID,\"weight\":\"5\",\"unit_price\":\"4.00\"}],\"method\":\"credit\",\"contact_name\":\"验收赊客\",\"contact_phone\":\"${CM_PHONE}\",\"discount_amount\":\"1.50\",\"idempotency_key\":\"${CM_KEY}-walkin\"}" > "$CM_JSON"
curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$CM_JSON" "$BASE/api/settlements" | "$PY" -c '
import sys, json
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
assert b["amount"] == "18.50" and b["gross_amount"] == "20.00" and b["discount_amount"] == "1.50" and b["method"] == "credit", b
'
# 无手机号赊账拒绝 422
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "$AH" -H 'Content-Type: application/json' "$BASE/api/settlements" -d "{\"items\":[{\"category_id\":$CID,\"weight\":\"1\"}],\"method\":\"credit\"}")" = "422"

# 2) 登录用户订单赊账（u:<user_id> 归集）→ 小程序「我的欠款」可读
CM_OID=$(curl -s -X POST -H "Authorization: Bearer mock-verify-credit-user" -H "Content-Type: application/json" "$BASE/api/orders" \
  -d "{\"type\":\"dropoff\",\"items\":[{\"category_id\":$CID,\"weight\":\"2\"}]}" \
  | "$PY" -c "import sys,json;print(json.load(sys.stdin)['id'])")
curl -s -X POST -H "$AH" "$BASE/api/admin/orders/$CM_OID/accept" | grep -q '"status":"accepted"'
test "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/admin/credits")" = "401"
curl -s -X POST -H "$AH" -H "Content-Type: application/json" "$BASE/api/settlements" \
  -d "{\"order_id\":$CM_OID,\"items\":[{\"category_id\":$CID,\"weight\":\"2\",\"unit_price\":\"10.00\"}],\"method\":\"credit\",\"contact_phone\":\"${CM_PHONE}\"}" | grep -q '"method":"credit"'
curl -s -H "Authorization: Bearer mock-verify-credit-user" "$BASE/api/credits/mine" | "$PY" -c '
import sys, json
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
assert b["balance"] == "20.00" and len(b["records"]) == 1 and b["records"][0]["kind"] == "debit", b
'
export CM_PHONE CM_KEY CM_OID
curl -s -H "$AH" "$BASE/api/admin/credits" | "$PY" -c '
import os, sys, json
from decimal import Decimal
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
assert b["customer_count"] >= 2 and Decimal(b["total_balance"]) >= Decimal("38.50")
hit = [i for i in b["items"] if i["customer_key"] == "p:" + os.environ["CM_PHONE"]]
assert len(hit) == 1 and hit[0]["balance"] == "18.50" and hit[0]["phone"] == os.environ["CM_PHONE"], b
'

# 3) 超还 422；还款幂等与余额扣减
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "$AH" -H 'Content-Type: application/json' "$BASE/api/admin/credits/repay" -d "{\"customer_key\":\"p:${CM_PHONE}\",\"amount\":\"99.00\",\"method\":\"cash\"}")" = "422"
printf '%s' "{\"customer_key\":\"p:${CM_PHONE}\",\"amount\":\"10.00\",\"method\":\"cash\",\"idempotency_key\":\"${CM_KEY}-repay\"}" > "$CM_JSON"
curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$CM_JSON" "$BASE/api/admin/credits/repay" | "$PY" -c '
import sys, json
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
assert b["balance"] == "8.50", b
'
curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$CM_JSON" "$BASE/api/admin/credits/repay" | "$PY" -c '
import sys, json
assert json.loads(sys.stdin.buffer.read().decode("utf-8"))["balance"] == "8.50", "还款幂等重放不得重复扣减"
'
rm -f "$CM_JSON"

# 4) 台账口径：repay 独立 kind 不计 income/expense，汇总拆「已付」与「赊账挂账」
curl -s -H "$AH" "$BASE/api/ledger?kind=repay&page_size=50" | "$PY" -c '
import sys, json
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
assert b["total"] >= 1 and all(r["kind"] == "repay" for r in b["rows"])
assert any(r["method"] == "cash" and r["amount"] == "10.00" for r in b["rows"]), b["rows"]
'
curl -s -H "$AH" "$BASE/api/ledger?kind=all&page_size=50" | "$PY" -c '
import sys, json
from decimal import Decimal
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
for k in ("month_paid", "month_credit", "month_repay", "today_credit"):
    assert k in b, f"台账缺少 {k}"
assert Decimal(b["month_credit"]) >= Decimal("18.50") and Decimal(b["month_repay"]) >= Decimal("10.00"), b
assert any(r["kind"] == "expense" and r["method"] == "credit" for r in b["rows"]), "赊账支出须带 method=credit 徽标依据"
'

# 5) 混装一口价收购→拆包→库存总净重守恒 + 幂等
MB_JSON=$(mktemp)
printf '%s' "{\"total_weight\":\"20.00\",\"gross_amount\":\"66.66\",\"discount_amount\":\"0.66\",\"method\":\"cash\",\"contact_phone\":\"${CM_PHONE}\",\"idempotency_key\":\"${CM_KEY}-mb\"}" > "$MB_JSON"
MB_ID=$(curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$MB_JSON" "$BASE/api/admin/mixed-batches" | "$PY" -c '
import sys, json
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
assert b["amount"] == "66.00" and b["gross_amount"] == "66.66" and b["remaining_weight"] == "20.00" and b["batch_no"].startswith("MB"), b
print(b["id"])
')
MB_ID2=$(curl -s -X POST -H "$AH" -H "Content-Type: application/json" --data-binary @"$MB_JSON" "$BASE/api/admin/mixed-batches" | "$PY" -c "import sys,json;print(json.load(sys.stdin)['id'])")
test "$MB_ID" = "$MB_ID2"
rm -f "$MB_JSON"
# 收购本身入库 20kg 到「混装暂存」；守恒口径应为「收购后拆包前 == 全部拆完后」且暂存净结余归零
STAGING_NET_JSON=$(curl -s -H "$AH" "$BASE/api/inventory?page_size=100")
BEFORE_INV=$(printf '%s' "$STAGING_NET_JSON" | "$PY" -c "import sys,json;print(json.load(sys.stdin)['total_weight'])")
export BEFORE_INV
export MB_ID CID
curl -s -X POST -H "$AH" -H "Content-Type: application/json" "$BASE/api/admin/mixed-batches/$MB_ID/sort" \
  -d "{\"items\":[{\"category_id\":$CID,\"weight\":\"12.00\"}],\"idempotency_key\":\"${CM_KEY}-sort1\"}" | "$PY" -c '
import sys, json
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
assert b["remaining_weight"] == "8.00" and b["status"] == "open" and b["sorted_weight"] == "12.00", b
'
# 超拆 422
test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "$AH" -H 'Content-Type: application/json' "$BASE/api/admin/mixed-batches/$MB_ID/sort" -d "{\"items\":[{\"category_id\":$CID,\"weight\":\"9.00\"}]}")" = "422"
curl -s -X POST -H "$AH" -H "Content-Type: application/json" "$BASE/api/admin/mixed-batches/$MB_ID/sort" \
  -d "{\"items\":[{\"category_id\":$CID,\"weight\":\"8.00\"}],\"idempotency_key\":\"${CM_KEY}-sort2\"}" | "$PY" -c '
import sys, json
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
assert b["status"] == "closed" and b["remaining_weight"] == "0.00" and b["sorted_weight"] == "20.00", b
'
curl -s -H "$AH" "$BASE/api/inventory?page_size=100" | "$PY" -c '
import sys, json, os
from decimal import Decimal
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
before = Decimal(os.environ["BEFORE_INV"])
assert Decimal(b["total_weight"]) == before, f"拆包后库存总净重应恒等: {before} != {b['total_weight']}"
# 本批次在 SQL 里 net weight（in-out by mixed_batch_id + 暂存流水）归零由暂存守恒保证
' 
BEFORE_INV="$BEFORE_INV" "$PY" - <<'PY'
import os
from decimal import Decimal
from sqlalchemy import create_engine, text
engine = create_engine(os.environ["DATABASE_URL"])
with engine.connect() as conn:
    net = conn.execute(text("""
        SELECT COALESCE(SUM(CASE WHEN direction='in' THEN weight ELSE -weight END), 0)
        FROM inventory_flows WHERE mixed_batch_id = :bid AND category_id = (SELECT id FROM categories WHERE name='混装暂存' AND parent_id IS NOT NULL LIMIT 1)
    """), {"bid": int(os.environ["MB_ID"])}).scalar()
assert Decimal(net) == Decimal("0.00"), f"本批次混装暂存净结余应为 0: {net}"
engine.dispose()
PY

# 6) 通知 hermetic：WECHAT_TPL_* 清空时写 skipped 且绝不外呼（无 sent 记录）
curl -s "$BASE/api/site" | "$PY" -c '
import sys, json
b = json.loads(sys.stdin.buffer.read().decode("utf-8"))
assert b.get("wechat_tpl_accept") == "" and b.get("wechat_tpl_reslot") == "" and b.get("wechat_tpl_done") == "", b
'
CM_OID="$CM_OID" "$PY" - <<'PY'
import os
from sqlalchemy import create_engine, text
engine = create_engine(os.environ["DATABASE_URL"])
with engine.connect() as conn:
    rows = conn.execute(text("SELECT status, detail FROM notification_logs WHERE order_id = :oid"), {"oid": int(os.environ["CM_OID"])}).all()
assert rows, "订单事件应写入通知日志（skipped）"
statuses = {r[0] for r in rows}
assert "sent" not in statuses and "skipped" in statuses, rows
assert any("模板未配置" in (r[1] or "") for r in rows), rows
engine.dispose()
print("credits/mixed/notify verify segment OK")
PY
