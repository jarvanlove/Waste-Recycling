#!/usr/bin/env bash
# 下单链路全链路验收：需要 PostgreSQL 在线；脚本自起 uvicorn（8010 避开开发端口），结束时回收。
# 0.19.0：业务断言按域拆至 scripts/verify/*.sh（顶层 source 共享变量），主入口统一持有 EXIT 清理。
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)" || exit 1
export PATH="/c/Work/application/NodeJs:$PATH"
export PGPASSWORD=waste PGCLIENTENCODING=UTF8
export ADMIN_TOKEN=dev-admin-token
PG_BIN="/c/Work/application/PostgreSQL/16/bin"
PY="$ROOT/server/.venv/Scripts/python.exe"
BASE="http://localhost:8010"

# 统一初始化本轮拥有的资源句柄：防止调用方导出的同名变量/PID 被 cleanup 误删或误杀
LLM_SNAPSHOT="" SALE_JSON="" CSV_TMP="" OUT_JSON="" RETRY_JSON="" OVER_JSON=""
IDEM_JSON="" ADDR_JSON="" ASK_JSON="" SITE_JSON="" SITE_RESTORE="" CAT_JSON=""
UV_PID="" LIVE_PID=""

# 0.13.0 修复轮 F4：快照并恢复问答段前置引擎的全部四字段（含中断路径的 EXIT trap 兜底）
# 返回 0 = 无需恢复或恢复成功；返回 1 = 恢复失败并保留快照文件供人工恢复
restore_llm() {
  [ -n "$LLM_SNAPSHOT" ] && [ -s "$LLM_SNAPSHOT" ] || return 0
  "$PY" -c "
import sys, json
body = json.loads(open(sys.argv[1], encoding='utf-8').read())
keys = ('llm_provider', 'llm_primary_model', 'llm_backup_model', 'llm_auto_refresh')
assert isinstance(body, dict) and all(k in body for k in keys), '快照缺少四字段'
print(json.dumps({k: body[k] for k in keys}, ensure_ascii=False))
" "$LLM_SNAPSHOT" > "$LLM_SNAPSHOT.restore" 2>/dev/null || return 1
  if ! curl -sf --max-time 10 -X PUT -H "$AH" -H 'Content-Type: application/json' "$BASE/api/admin/llm/settings" \
    --data-binary @"$LLM_SNAPSHOT.restore" > /dev/null 2>&1; then
    echo "ERROR: LLM 设置恢复失败，快照保留于 $LLM_SNAPSHOT（请人工 PUT 恢复）" >&2
    return 1
  fi
  return 0
}

cleanup() {
  local rc=$?
  if restore_llm; then
    [ -z "$LLM_SNAPSHOT" ] || rm -f "$LLM_SNAPSHOT" "$LLM_SNAPSHOT.restore" 2>/dev/null || true
  else
    [ "$rc" -ne 0 ] || rc=1
  fi
  local tmp_file pid
  for tmp_file in \
    "$SALE_JSON" "$CSV_TMP" "$OUT_JSON" "$RETRY_JSON" "$OVER_JSON" \
    "$IDEM_JSON" "$ADDR_JSON" "$ASK_JSON" \
    "$SITE_JSON" "$SITE_RESTORE" "$CAT_JSON"
  do
    [ -z "$tmp_file" ] || rm -f "$tmp_file" 2>/dev/null || true
  done
  for pid in "$LIVE_PID" "$UV_PID"; do
    if [ -n "$pid" ] && kill "$pid" 2>/dev/null; then
      wait "$pid" 2>/dev/null || true
    fi
  done
  exit "$rc"
}
trap cleanup EXIT

for segment in \
  00-infra.sh \
  10-orders.sh \
  20-ledger-inventory.sh \
  30-outbound-idempotency.sh \
  40-addresses-session.sh \
  50-agent-llm.sh \
  60-site-categories.sh \
  70-test-suites.sh \
  90-llm-live.sh
do
  source "$ROOT/scripts/verify/$segment"
done

echo "ORDERS SLICE VERIFICATION PASSED"
