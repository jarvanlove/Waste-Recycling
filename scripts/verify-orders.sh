#!/usr/bin/env bash
# 独立临时库 + 动态端口；服务确认退出、所有权删库成功后才打印 PASSED。
set -euo pipefail
# 任何外部程序启动前关闭自动导出并清除调用方删库授权，bash -a/SHELLOPTS 也不能旁路。
set +a
unset TEMP_DB_URL TEMP_DB_OWNER_TOKEN TEMP_DB_OWNER_OID
# 防止 bash -x 把含密码的 TEMP_DB_URL/DATABASE_URL 写入调试日志；全脚本保持关闭。
{ set +x; } 2>/dev/null
# Python assert 不能承担安全/业务断言；禁止优化模式移除全部验收检查。
unset PYTHONOPTIMIZE PYTEST_ADDOPTS
ROOT="$(git rev-parse --show-toplevel)" || exit 1
export PATH="/c/Work/application/NodeJs:$PATH"
export PGCLIENTENCODING=UTF8 PGCONNECT_TIMEOUT=10
export PGOPTIONS="-c statement_timeout=30000 -c lock_timeout=10000"
export ADMIN_TOKEN=dev-admin-token
PY="$ROOT/server/.venv/Scripts/python.exe"
PORT="$("$PY" -c 'import socket,sys; s=socket.socket(); s.bind(("127.0.0.1", 0)); port=s.getsockname()[1]; s.close(); sys.stdout.write(str(port))')"
BASE="http://127.0.0.1:$PORT"

curl() { command curl -q --noproxy '*' --connect-timeout 2 --max-time 30 "$@"; }

# 删除授权不得经 uvicorn/npm/Node/pytest 等无关后代传播；仅最终 drop 子 Shell 接收。
SALE_JSON="" CSV_TMP="" OUT_JSON="" RETRY_JSON="" OVER_JSON=""
IDEM_JSON="" ADDR_JSON="" ASK_JSON="" SITE_JSON="" SITE_RESTORE="" CAT_JSON=""
UV_PID="" LIVE_PID="" LIVE_BASE="" TEMP_DB_URL="" TEMP_DB_DROPPED=0 PYTEST_XML=""
UV_LOG="" LIVE_LOG=""
PROBE_CLOSED=10

check_tree_capability() {
  local platform=""
  if ! platform="$(uname -s 2>/dev/null)"; then
    echo "ERROR: platform_unrecognized：无法执行 uname，拒绝创建临时库或启动服务" >&2
    return 1
  fi
  case "$platform" in
    MINGW*|MSYS*|CYGWIN*) ;;
    *)
      echo "ERROR: platform_unrecognized：验收仅支持 Windows Git Bash，未知平台输出 [$platform] 拒绝创建临时库" >&2
      return 1
      ;;
  esac
  if ! command -v taskkill >/dev/null 2>&1 || ! command -v powershell.exe >/dev/null 2>&1 \
    || ! command -v ps >/dev/null 2>&1 || ! command -v timeout >/dev/null 2>&1 || ! command -v awk >/dev/null 2>&1; then
    echo "ERROR: windows_process_tree_unavailable：缺少 taskkill、powershell.exe、ps、awk 或 GNU timeout，拒绝创建临时库或启动服务" >&2
    return 1
  fi
  if ! ps -W >/dev/null 2>&1 || ! timeout --kill-after=2s 10s true >/dev/null 2>&1; then
    echo "ERROR: windows_process_tree_unavailable：ps -W 或 GNU timeout（--kill-after）不可用，拒绝创建临时库或启动服务" >&2
    return 1
  fi
  # 实测 stop_pid 使用的 ps -W -p 查询与首列 MSYS PID 精确匹配格式，拒绝在预检后才发现无法可靠映射 WINPID。
  local self_ps=""
  if ! self_ps="$(ps -W -p "$$" 2>/dev/null)"; then
    echo "ERROR: windows_process_tree_unavailable：ps -W -p 查询失败，拒绝创建临时库或启动服务" >&2
    return 1
  fi
  if ! printf '%s\n' "$self_ps" | awk -v want="$$" '
    NR == 1 { if ($1 != "PID" || $4 != "WINPID") bad = 1; next }
    { if ($1 != want || $4 !~ /^[0-9]+$/ || $4+0 <= 0) bad = 1; seen++; wpid = $4 }
    END { if (bad || seen != 1) exit 1 }
  ' >/dev/null 2>&1; then
    echo "ERROR: windows_process_tree_unavailable：ps -W -p 输出无法唯一映射当前 MSYS PID，拒绝创建临时库或启动服务" >&2
    return 1
  fi
}

stop_pid() {
  local pid="$1" winpid="" platform="" windows=0
  [ -n "$pid" ] || return 0
  if ! kill -0 "$pid" 2>/dev/null; then
    wait "$pid" 2>/dev/null || true
    echo "ERROR: 服务根进程 $pid 已提前退出，无法证明后代退出，保留临时库并判定失败" >&2
    return 1
  fi
  if ! platform="$(uname -s 2>/dev/null)"; then
    echo "ERROR: platform_unrecognized：无法执行 uname，拒绝降级为单进程 kill" >&2
    return 1
  fi
  case "$platform" in
    MINGW*|MSYS*|CYGWIN*) windows=1 ;;
    *)
      echo "ERROR: platform_unrecognized：验收仅支持 Windows Git Bash，未知平台输出 [$platform] 拒绝操作" >&2
      return 1
      ;;
  esac
  if [ "$windows" -eq 1 ]; then
    if ! command -v taskkill >/dev/null 2>&1 || ! command -v awk >/dev/null 2>&1; then
      echo "ERROR: windows_process_tree_unavailable：缺少 taskkill 或 awk，拒绝降级为单进程 kill" >&2
      return 1
    fi
    # Git Bash $! 是 MSYS PID；必须确认 ps 退出码为 0 且唯一行首列等于目标 PID，才取第四列 WINPID 交给 taskkill。
    local ps_out=""
    if ! ps_out="$(ps -W -p "$pid" 2>/dev/null)"; then
      echo "ERROR: ps -W 查询服务进程 $pid 非零退出，拒绝按不可靠输出终止进程树" >&2
      return 1
    fi
    if ! winpid="$(printf '%s\n' "$ps_out" | awk -v want="$pid" '
      NR == 1 { if ($1 != "PID" || $4 != "WINPID") bad = 1; next }
      { if ($1 != want || $4 !~ /^[0-9]+$/ || $4+0 <= 0) bad = 1; seen++; wpid = $4 }
      END { if (bad || seen != 1) exit 1; print wpid }
    ')" || [[ ! "$winpid" =~ ^[0-9]+$ ]]; then
      echo "ERROR: 无法唯一解析服务进程 $pid 的 Windows PID" >&2
      return 1
    fi
    if ! timeout --kill-after=2s 10s taskkill //PID "$winpid" //T //F >/dev/null 2>&1; then
      echo "ERROR: 无法终止 Windows 服务进程树 $pid/$winpid" >&2
      return 1
    fi
  elif ! kill "$pid" 2>/dev/null; then
    echo "ERROR: 无法终止服务进程 $pid" >&2
    return 1
  fi
  for _ in $(seq 1 20); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.25
  done
  if kill -0 "$pid" 2>/dev/null; then
    if [ "$windows" -eq 1 ]; then
      if ! timeout --kill-after=2s 10s taskkill //PID "$winpid" //T //F >/dev/null 2>&1; then
        echo "ERROR: 无法强杀 Windows 服务进程树 $pid/$winpid" >&2
        return 1
      fi
    elif ! kill -9 "$pid" 2>/dev/null; then
      echo "ERROR: 无法强杀服务进程 $pid" >&2
      return 1
    fi
  fi
  for _ in $(seq 1 20); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.25
  done
  if kill -0 "$pid" 2>/dev/null; then
    echo "ERROR: 服务进程 $pid 未退出，保留临时库并判定失败" >&2
    return 1
  fi
  wait "$pid" 2>/dev/null || true
}

service_probe() {
  # Socket timeouts are per read; a trickling status line/header needs a wall-clock gate.
  timeout --kill-after=1s 8s "$PY" - "$1/health" <<'PY'
import http.client
import os
import socket
import subprocess
import sys
from urllib.parse import urlsplit


def listener_state(port):
    if os.name != "nt":
        return 2
    # This Windows host may drop refused localhost connections instead of returning
    # ECONNREFUSED. The kernel listener table distinguishes a silent worker from no listener.
    command = (
        f"try {{ $rows = @(Get-NetTCPConnection -State Listen -ErrorAction Stop | "
        f"Where-Object {{ $_.LocalPort -eq {port} }}) }} catch {{ exit 2 }}; "
        "if ($rows.Count -gt 0) { 'LISTENING' } else { 'CLOSED' }"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 2
    if result.returncode != 0:
        return 2
    marker = result.stdout.strip()
    if marker == "LISTENING":
        return 0
    # Only an explicit, successfully queried kernel-table receipt means closed.
    return 10 if marker == "CLOSED" else 2


url = urlsplit(sys.argv[1])
if url.scheme != "http" or not url.hostname:
    raise SystemExit(2)
port = url.port or 80
conn = http.client.HTTPConnection(url.hostname, port, timeout=2)
try:
    conn.request("GET", url.path or "/health")
    conn.getresponse()
    # Any valid HTTP response headers (including 500/503) prove a process is alive.
    # Do not read the body: a trickling or broken body cannot change that fact.
    raise SystemExit(0)
except ConnectionRefusedError:
    raise SystemExit(listener_state(port))
except (socket.timeout, TimeoutError):
    raise SystemExit(listener_state(port))
except OSError as exc:
    if getattr(exc, "winerror", None) == 10061:
        raise SystemExit(listener_state(port))
    raise SystemExit(listener_state(port))
except http.client.HTTPException:
    raise SystemExit(listener_state(port))
finally:
    conn.close()
PY
  local probe_rc=$?
  if [ "$probe_rc" -eq 124 ] || [ "$probe_rc" -eq 137 ]; then
    return 2
  fi
  return "$probe_rc"
}

cleanup() {
  local rc=$?
  local tmp_file pid stop_failed=0 probe_rc
  trap - EXIT
  for tmp_file in \
    "$SALE_JSON" "$CSV_TMP" "$OUT_JSON" "$RETRY_JSON" "$OVER_JSON" \
    "$IDEM_JSON" "$ADDR_JSON" "$ASK_JSON" \
    "$SITE_JSON" "$SITE_RESTORE" "$CAT_JSON"
  do
    [ -z "$tmp_file" ] || rm -f "$tmp_file" 2>/dev/null || true
  done
  for pid in "$LIVE_PID" "$UV_PID"; do stop_pid "$pid" || stop_failed=1; done
  # 进程树之外再看真实端口：任何 HTTP 状态都代表残留服务；探测异常也不得视为退出。
  if service_probe "$BASE"; then
    echo "ERROR: 主验收端口仍有 HTTP 响应或监听进程，保留临时库并判定失败" >&2
    stop_failed=1
  else
    probe_rc=$?
    if [ "$probe_rc" -ne "$PROBE_CLOSED" ]; then
      echo "ERROR: 无法确认主验收端口已关闭（probe=$probe_rc），保留临时库并判定失败" >&2
      stop_failed=1
    fi
  fi
  if [ -n "$LIVE_BASE" ]; then
    if service_probe "$LIVE_BASE"; then
      echo "ERROR: 实弹端口仍有 HTTP 响应或监听进程，保留临时库并判定失败" >&2
      stop_failed=1
    else
      probe_rc=$?
      if [ "$probe_rc" -ne "$PROBE_CLOSED" ]; then
        echo "ERROR: 无法确认实弹端口已关闭（probe=$probe_rc），保留临时库并判定失败" >&2
        stop_failed=1
      fi
    fi
  fi
  if [ "$stop_failed" -ne 0 ]; then
    rc=1
  elif [ -n "$TEMP_DB_URL" ] && [ "$TEMP_DB_DROPPED" -eq 0 ]; then
    # 子 Shell 内置 export 后直接 exec：URL/token/OID 不进入外部 env 或其他程序 argv。
    if ! (
      export TEMP_DB_URL TEMP_DB_OWNER_TOKEN TEMP_DB_OWNER_OID
      exec "$PY" "$ROOT/scripts/db/temp_db.py" drop
    ); then
      echo "ERROR: 临时验收库清理失败" >&2
      rc=1
    else
      TEMP_DB_DROPPED=1
    fi
  fi
  if [ "$rc" -eq 0 ]; then
    [ -z "$UV_LOG" ] || rm -f "$UV_LOG" 2>/dev/null || true
    [ -z "$LIVE_LOG" ] || rm -f "$LIVE_LOG" 2>/dev/null || true
    [ -z "$PYTEST_XML" ] || rm -f "$PYTEST_XML" 2>/dev/null || true
    echo "ORDERS SLICE VERIFICATION PASSED"
  else
    [ -z "$UV_LOG" ] || echo "保留主服务日志：$UV_LOG" >&2
    [ -z "$LIVE_LOG" ] || echo "保留实弹服务日志：$LIVE_LOG" >&2
    [ -z "$PYTEST_XML" ] || echo "保留 pytest JUnit：$PYTEST_XML" >&2
  fi
  exit "$rc"
}
trap cleanup EXIT

check_tree_capability
CREATE_OUTPUT="$("$PY" "$ROOT/scripts/db/temp_db.py" create --prefix verify)"
case "$CREATE_OUTPUT" in *$'\n'*$'\n'*) ;; *) echo "ERROR: 临时库所有权回执不完整" >&2; exit 1 ;; esac
TEMP_DB_URL="${CREATE_OUTPUT%%$'\n'*}"
OWNER_REST="${CREATE_OUTPUT#*$'\n'}"
TEMP_DB_OWNER_TOKEN="${OWNER_REST%%$'\n'*}"
TEMP_DB_OWNER_OID="${OWNER_REST#*$'\n'}"
if [ -z "$TEMP_DB_URL" ] || [ -z "$TEMP_DB_OWNER_TOKEN" ] || [ -z "$TEMP_DB_OWNER_OID" ] || [[ "$TEMP_DB_OWNER_OID" == *$'\n'* ]]; then
  echo "ERROR: 临时库 URL/令牌/创建 OID 回执不完整" >&2
  exit 1
fi
# 显式撤销 export 属性后再冻结；子 Shell 只在最终 drop 内 export + exec。
export -n TEMP_DB_URL TEMP_DB_OWNER_TOKEN TEMP_DB_OWNER_OID
readonly TEMP_DB_URL TEMP_DB_OWNER_TOKEN TEMP_DB_OWNER_OID
unset CREATE_OUTPUT OWNER_REST
export DATABASE_URL="$TEMP_DB_URL"
VERIFY_SITE_MARK="verify-$$-$RANDOM"
export VERIFY_SITE_MARK
"$PY" - <<'PY'
import os
from sqlalchemy import create_engine, text
engine = create_engine(os.environ["DATABASE_URL"])
with engine.connect() as conn:
    migrated_name = conn.execute(text("SELECT name FROM site_settings WHERE id=1")).scalar_one()
if migrated_name != "仓笑":
    raise SystemExit(f"品牌前向迁移未生效：{migrated_name!r}，拒绝用验收标记掩盖")
with engine.begin() as conn:
    conn.execute(text("UPDATE site_settings SET name=:mark WHERE id=1"), {"mark": os.environ["VERIFY_SITE_MARK"]})
engine.dispose()
PY

for segment in \
  00-infra.sh \
  10-orders.sh \
  20-ledger-inventory.sh \
  25-credits-mixed-notify.sh \
  30-outbound-idempotency.sh \
  40-addresses-session.sh \
  50-agent-llm.sh \
  60-site-categories.sh \
  70-test-suites.sh \
  90-llm-live.sh
do
  source "$ROOT/scripts/verify/$segment"
done
