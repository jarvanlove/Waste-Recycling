# 0.13.0/0.17.0 问答段：rule 前置、多品类/按件卡片、登录 503、查单/越权/域外、四字段快照还原
# 0.13.0：问答段前置引擎为 rule（确定性、零外网），结束后按全字段快照还原。
# 修复轮 F4：必须快照全部四字段——只存 provider 会把用户已配模型/自动刷新清空；
# 且中断（断言失败退出）会把 rule 留在库里，故恢复逻辑挂进 EXIT trap。
LLM_SNAPSHOT=$(mktemp)
curl -sf -H "$AH" "$BASE/api/admin/llm/settings" > "$LLM_SNAPSHOT"
# 首次改写前校验快照四字段齐全，避免把错误页快照留作恢复源
"$PY" -c "
import sys, json
body = json.loads(open(sys.argv[1], encoding='utf-8').read())
for k in ('llm_provider', 'llm_primary_model', 'llm_backup_model', 'llm_auto_refresh'):
    assert k in body, f'LLM 快照缺少 {k}'
assert isinstance(body['llm_auto_refresh'], bool)
" "$LLM_SNAPSHOT"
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
# 恢复责任已履行并核对一致：清理快照并解除 EXIT trap 的二次恢复，避免覆盖后续测试期间管理员的新保存
rm -f "$LLM_SNAPSHOT" "$LLM_SNAPSHOT.restore"
LLM_SNAPSHOT=""
node "$ROOT/miniprogram/scripts/test-login-page.mjs" | grep -q "OK login"

