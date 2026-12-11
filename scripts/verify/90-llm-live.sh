# 外网实弹段（可选）：VERIFY_LLM_LIVE=1 时跑真 code2session 契约与官方模型列表（耗 token，默认跳过）
if [ "${VERIFY_LLM_LIVE:-0}" = "1" ]; then
  if curl -sf "http://localhost:8012/health" > /dev/null 2>&1; then
    echo "ERROR: 8012 已有服务在跑，请先释放端口再跑实弹段" >&2
    exit 1
  fi
  cd "$ROOT/server"
  ./.venv/Scripts/python.exe -m uvicorn app.main:app --port 8012 > /tmp/verify-live-uvicorn.log 2>&1 &
  LIVE_PID=$!
  LIVE_READY=0
  for i in $(seq 1 30); do
    if ! kill -0 "$LIVE_PID" 2>/dev/null; then
      echo "ERROR: 8012 uvicorn 启动即退出，详见 /tmp/verify-live-uvicorn.log" >&2
      exit 1
    fi
    if curl -sf "http://localhost:8012/health" > /dev/null 2>&1; then LIVE_READY=1; break; fi
    sleep 0.5
  done
  [ "$LIVE_READY" = "1" ] || { echo "ERROR: 8012 uvicorn 健康检查超时" >&2; exit 1; }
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
  LIVE_PID=""
  echo "LIVE SEGMENT PASSED（真微信/真供应商接口）"
fi
