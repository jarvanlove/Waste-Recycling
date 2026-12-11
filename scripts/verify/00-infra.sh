# 基础设施：PG 在线校验、迁移 head、种子数据、8010 uvicorn（UV_PID 由主入口统一回收）
"$PG_BIN/pg_isready.exe" -h 127.0.0.1 -U waste > /dev/null
cd "$ROOT/server"
./.venv/Scripts/alembic.exe current 2>/dev/null | grep -q "(head)"
./.venv/Scripts/python.exe scripts/seed_categories.py --with-demo-prices > /dev/null

# 0.13.0：空值 env 覆盖微信凭据（登录 503 契约 hermetic）；注入本地不可达的占位 LLM 双 key（引擎置 rule 零外网，
# 同时让无真实 .env 密钥的干净机器也能通过双供应商 configured 断言；8012 实弹段不继承此 env，仍读真实 .env）
# 0.14.0：注入确定性 SESSION_SECRET，使 Bearer 凭证链可在 hermetic 环境正/负向验收
# 0.14.0 修复轮：MOCK_LOGIN_ENABLED/TTL 显式钉值——0.14 起 mock 默认关闭，且不得继承根 .env 本地覆盖
if curl -sf "$BASE/health" > /dev/null 2>&1; then
  echo "ERROR: $BASE 已有服务在跑，请先释放 8010 端口再验收" >&2
  exit 1
fi
env WECHAT_APPID= WECHAT_SECRET= SESSION_SECRET=verify-session-secret \
  MOCK_LOGIN_ENABLED=true SESSION_TTL_SECONDS=604800 \
  MINIMAX_API_KEY=verify-hermetic MINIMAX_BASE_URL=http://127.0.0.1:9 \
  DEEPSEEK_API_KEY=verify-hermetic DEEPSEEK_BASE_URL=http://127.0.0.1:9 \
  ./.venv/Scripts/python.exe -m uvicorn app.main:app --port 8010 > /tmp/verify-orders-uvicorn.log 2>&1 &
UV_PID=$!
UV_READY=0
for i in $(seq 1 20); do
  if ! kill -0 "$UV_PID" 2>/dev/null; then
    echo "ERROR: 8010 uvicorn 启动即退出，详见 /tmp/verify-orders-uvicorn.log" >&2
    exit 1
  fi
  if curl -sf "$BASE/health" > /dev/null 2>&1; then UV_READY=1; break; fi
  sleep 0.5
done
[ "$UV_READY" = "1" ] || { echo "ERROR: 8010 uvicorn 健康检查超时" >&2; exit 1; }
