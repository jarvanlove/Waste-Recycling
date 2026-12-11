# 站点信息 PUT/恢复默认 + 品类 CRUD/改型同步 unit/引用守卫 + 整数 SQL 自清理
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
# 复用应用 engine 确保与 API 连同一 DATABASE_URL，杜绝跨库误删；整数参数绑定避开中文编码坑）
(cd "$ROOT/server" && "$PY" -c "
import sys
from sqlalchemy import text
from app.database import engine
leaf_id, parent_id = int(sys.argv[1]), int(sys.argv[2])
with engine.begin() as conn:
    conn.execute(text('delete from price_items where category_id = :cid'), {'cid': leaf_id})
    conn.execute(text('delete from categories where id in (:lid, :pid)'), {'lid': leaf_id, 'pid': parent_id})
" "$LEAF_ID" "$PARENT_ID")
test "$(curl -s -o /dev/null -w '%{http_code}' -X DELETE -H "$AH" "$BASE/api/categories/$LEAF_ID")" = "404"
test "$(curl -s -o /dev/null -w '%{http_code}' -X DELETE -H "$AH" "$BASE/api/categories/$PARENT_ID")" = "404"

