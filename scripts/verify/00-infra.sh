# 基础设施：临时库已由主入口完成连接/迁移/seed；动态端口 + 站点唯一标记证明实例。
cd "$ROOT/server"

# 空值覆盖微信凭据；LLM 双 key 指向本地不可达地址，rule 引擎保证零外网。
# DATABASE_URL 由父进程继承，不再作为 env 命令行参数暴露。
if curl -sf "$BASE/health" > /dev/null 2>&1; then
  echo "ERROR: $BASE 已有服务在跑，请重新分配端口再验收" >&2
  exit 1
fi
UV_LOG=$(mktemp /tmp/verify-orders-uvicorn.XXXXXX)
env UVICORN_RELOAD=0 WEB_CONCURRENCY=1 WECHAT_APPID= WECHAT_SECRET= WECHAT_TPL_ACCEPT= WECHAT_TPL_RESLOT= WECHAT_TPL_DONE= SESSION_SECRET=verify-session-secret \
  MOCK_LOGIN_ENABLED=true SESSION_TTL_SECONDS=604800 \
  MINIMAX_API_KEY=verify-hermetic MINIMAX_BASE_URL=http://127.0.0.1:9 \
  DEEPSEEK_API_KEY=verify-hermetic DEEPSEEK_BASE_URL=http://127.0.0.1:9 \
  ./.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" --workers 1 > "$UV_LOG" 2>&1 &
UV_PID=$!
UV_READY=0
for _ in $(seq 1 30); do
  if ! kill -0 "$UV_PID" 2>/dev/null; then
    echo "ERROR: $PORT uvicorn 启动即退出，详见 $UV_LOG" >&2
    exit 1
  fi
  if curl -sf "$BASE/api/site" | "$PY" -c '
import json, os, sys
body = json.loads(sys.stdin.buffer.read().decode("utf-8"))
if body.get("name") != os.environ["VERIFY_SITE_MARK"]:
    raise SystemExit("站点标记不符，拒绝写入其他实例")
' 2>/dev/null; then UV_READY=1; break; fi
  sleep 0.5
done
[ "$UV_READY" = "1" ] || { echo "ERROR: $PORT uvicorn 实例身份校验超时" >&2; exit 1; }
curl -sf "$BASE/health" > /dev/null || { echo "ERROR: $PORT /health 验收失败" >&2; exit 1; }

# 标记只用于启动身份校验；后续业务断言仍使用统一品牌。
"$PY" - <<'PY'
import os
from sqlalchemy import create_engine, text
engine = create_engine(os.environ["DATABASE_URL"])
with engine.begin() as conn:
    conn.execute(text("UPDATE site_settings SET name='仓笑' WHERE id=1"))
engine.dispose()
PY
