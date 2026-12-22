# 外网实弹段（可选）：VERIFY_LLM_LIVE=1 时跑真 code2session 契约与官方模型列表（耗 token，默认跳过）
if [ "${VERIFY_LLM_LIVE:-0}" = "1" ]; then
  LIVE_PORT="$("$PY" -c 'import socket,sys; s=socket.socket(); s.bind(("127.0.0.1", 0)); port=s.getsockname()[1]; s.close(); sys.stdout.write(str(port))')"
  LIVE_BASE="http://127.0.0.1:$LIVE_PORT"
  LIVE_SITE_MARK="$VERIFY_SITE_MARK-live"
  export LIVE_SITE_MARK
  "$PY" - <<'PY'
import os
from sqlalchemy import create_engine, text
engine = create_engine(os.environ["DATABASE_URL"])
with engine.begin() as conn:
    conn.execute(text("UPDATE site_settings SET name=:mark WHERE id=1"), {"mark": os.environ["LIVE_SITE_MARK"]})
engine.dispose()
PY
  if curl -sf "$LIVE_BASE/health" > /dev/null 2>&1; then
    echo "ERROR: $LIVE_BASE 已有服务在跑，请重新分配端口再跑实弹段" >&2
    exit 1
  fi
  cd "$ROOT/server"
  LIVE_LOG=$(mktemp /tmp/verify-live-uvicorn.XXXXXX)
  env UVICORN_RELOAD=0 WEB_CONCURRENCY=1 \
    ./.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port "$LIVE_PORT" --workers 1 > "$LIVE_LOG" 2>&1 &
  LIVE_PID=$!
  LIVE_READY=0
  for _ in $(seq 1 30); do
    if ! kill -0 "$LIVE_PID" 2>/dev/null; then
      echo "ERROR: $LIVE_PORT uvicorn 启动即退出，详见 $LIVE_LOG" >&2
      exit 1
    fi
    if curl -sf "$LIVE_BASE/api/site" | "$PY" -c '
import json, os, sys
body = json.loads(sys.stdin.buffer.read().decode("utf-8"))
if body.get("name") != os.environ["LIVE_SITE_MARK"]:
    raise SystemExit("实弹段站点标记不符")
' 2>/dev/null; then LIVE_READY=1; break; fi
    sleep 0.5
  done
  [ "$LIVE_READY" = "1" ] || { echo "ERROR: $LIVE_PORT uvicorn 实例身份校验超时" >&2; exit 1; }
  curl -sf "$LIVE_BASE/health" > /dev/null || { echo "ERROR: $LIVE_PORT /health 验收失败" >&2; exit 1; }
  # 假 code：微信 errcode 40029 → 422（登录端点契约：凭证类错误必须可重试语义）
  test "$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' "$LIVE_BASE/api/auth/login" -d '{"code":"fake-code-0"}')" = "422"
  for P in minimax deepseek; do
    curl -s -H "$AH" "$LIVE_BASE/api/admin/llm/models?provider=$P" | "$PY" -c "
import sys, json
body = json.loads(sys.stdin.buffer.read().decode('utf-8'))
assert isinstance(body['models'], list) and body['models'], '$P 官方模型列表必须非空'
assert all(type(m) is str for m in body['models'])
"
  done
  stop_pid "$LIVE_PID" || exit 1
  LIVE_PID=""
  echo "LIVE SEGMENT PASSED（真微信/真供应商接口）"
fi
