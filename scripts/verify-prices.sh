#!/usr/bin/env bash
# 价目表链路全链路验收：需要 PostgreSQL 在线；脚本自起 uvicorn/vite，结束时回收。
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)" || exit 1
export PATH="/c/Work/application/NodeJs:$PATH"
export PGPASSWORD=waste PGCLIENTENCODING=UTF8
PG_BIN="/c/Work/application/PostgreSQL/16/bin"

"$PG_BIN/pg_isready.exe" -h 127.0.0.1 -U waste > /dev/null
cd "$ROOT/server"
./.venv/Scripts/alembic.exe current 2>/dev/null | grep -q "(head)"
./.venv/Scripts/python.exe scripts/seed_categories.py --with-demo-prices > /dev/null

./.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000 > /tmp/verify-prices-uvicorn.log 2>&1 &
UV_PID=$!
VITE_PID=""
trap 'kill ${UV_PID:-} ${VITE_PID:-} 2>/dev/null || true' EXIT
for i in $(seq 1 20); do curl -sf http://localhost:8000/health > /dev/null 2>&1 && break; sleep 0.5; done

# API 冒烟：今日价目有数据
curl -s http://localhost:8000/api/prices/today | grep -q '"unit_price"'

# 调价 → 回读反映新价 → 日志有记录（用最后一个品类演示，改回原值保持幂等）
CID=$(curl -s -H "X-Admin-Token: dev-admin-token" http://localhost:8000/api/prices/categories | "$ROOT/server/.venv/Scripts/python.exe" -c "import sys,json;rows=json.load(sys.stdin)['items'];print(rows[-1]['category_id'])")
OLD=$(curl -s -H "X-Admin-Token: dev-admin-token" http://localhost:8000/api/prices/categories | "$ROOT/server/.venv/Scripts/python.exe" -c "import sys,json;rows=json.load(sys.stdin)['items'];print(rows[-1]['unit_price'])")
NEW=$(echo "$OLD" | awk '{printf "%.2f", $1 + 0.10}')
curl -s -X PUT -H "X-Admin-Token: dev-admin-token" http://localhost:8000/api/prices/today -H "Content-Type: application/json" \
  -d "{\"items\":[{\"category_id\":$CID,\"unit_price\":\"$NEW\"}]}" | grep -q "\"$NEW\""
curl -s -H "X-Admin-Token: dev-admin-token" "http://localhost:8000/api/prices/changes?category_id=$CID" | grep -q "\"new_price\":\"$NEW\""
# 改回原价
curl -s -X PUT -H "X-Admin-Token: dev-admin-token" http://localhost:8000/api/prices/today -H "Content-Type: application/json" \
  -d "{\"items\":[{\"category_id\":$CID,\"unit_price\":\"$OLD\"}]}" > /dev/null

# 管理端 dev 服务器 + 代理
cd "$ROOT/admin"
npm run dev > /tmp/verify-prices-vite.log 2>&1 &
VITE_PID=$!
for i in $(seq 1 30); do curl -sf http://localhost:5173/prices > /dev/null 2>&1 && break; sleep 0.5; done
curl -s http://localhost:5173/api/prices/today | grep -q '"unit_price"'

# 测试套件
cd "$ROOT/server" && ./.venv/Scripts/python.exe -m pytest 2>&1 | tail -1
cd "$ROOT/admin" && npm test 2>&1 | grep -E "Test Files.*passed"
node "$ROOT/miniprogram/scripts/check-structure.mjs"
node "$ROOT/miniprogram/scripts/test-group-prices.mjs"

echo "PRICES SLICE VERIFICATION PASSED"
