#!/usr/bin/env bash
# 三镜对抗审查脚本化（codex CLI，只读沙箱）：
#   bash scripts/review.sh --intent "本切片目标与承诺" [--base HEAD | --staged] \
#     [--lenses skeptic,architect,minimalist] [--jobs 1|3] [--timeout 1200] [--out .reviews/<name>]
# 产出 review.diff、<lens>.prompt.txt、<lens>.md、<lens>.log 到 --out 目录（默认 .reviews/YYYYMMDD-HHMMSS/）。
set -euo pipefail

usage() {
  cat <<'EOF'
用法: bash scripts/review.sh --intent "<目标>" [选项]
  --intent <text>        切片目标与承诺（审查者挑战实现是否达成意图）
  --intent-file <path>   从文件读取意图（与 --intent 二选一）
  --base <ref>           diff 基线（默认 HEAD，含已暂存+未暂存；新文件需先 git add -N）
  --staged               仅审 git diff --cached
  --lenses <csv>         skeptic,architect,minimalist 的逗号分隔子集（默认全部三镜）
  --jobs <1|3>           串行 1（默认，省内存）或并发 3
  --timeout <sec>        单镜超时秒数（默认 1200，超时即回收并判 TIMEOUT）
  --out <dir>            产物目录（默认 .reviews/YYYYMMDD-HHMMSS/）
EOF
}

INTENT=""
INTENT_FILE=""
BASE="HEAD"
STAGED=0
LENSES_CSV="skeptic,architect,minimalist"
JOBS=1
TIMEOUT=1200
RUN_DIR=""

while [ $# -gt 0 ]; do
  case "$1" in
    --intent) INTENT="${2:-}"; shift 2 ;;
    --intent-file) INTENT_FILE="${2:-}"; shift 2 ;;
    --base) BASE="${2:-}"; STAGED=0; shift 2 ;;
    --staged) STAGED=1; shift ;;
    --lenses) LENSES_CSV="${2:-}"; shift 2 ;;
    --jobs) JOBS="${2:-}"; shift 2 ;;
    --timeout) TIMEOUT="${2:-}"; shift 2 ;;
    --out) RUN_DIR="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [ -n "$INTENT_FILE" ]; then
  [ -f "$INTENT_FILE" ] || { echo "意图文件不存在: $INTENT_FILE" >&2; exit 2; }
  INTENT="$(cat "$INTENT_FILE")"
fi
[ -n "${INTENT//[[:space:]]/}" ] || { echo "必须提供 --intent 或 --intent-file" >&2; exit 2; }
case "$JOBS" in 1|3) ;; *) echo "--jobs 仅支持 1 或 3" >&2; exit 2 ;; esac
[[ "$TIMEOUT" =~ ^[1-9][0-9]*$ ]] || { echo "--timeout 必须为正整数秒" >&2; exit 2; }

for cmd in git codex timeout cygpath; do
  command -v "$cmd" > /dev/null 2>&1 || { echo "缺少依赖命令: $cmd" >&2; exit 2; }
done

IFS=',' read -r -a LENS_LIST <<< "$LENSES_CSV"
[ "${#LENS_LIST[@]}" -gt 0 ] || { echo "--lenses 不能为空" >&2; exit 2; }
declare -A SEEN_LENS=()
for i in "${!LENS_LIST[@]}"; do
  lens="$(echo "${LENS_LIST[$i]}" | tr -d '[:space:]')"
  case "$lens" in skeptic|architect|minimalist) ;; *) echo "未知镜头: $lens" >&2; exit 2 ;; esac
  [ -z "${SEEN_LENS[$lens]:-}" ] || { echo "重复镜头: $lens" >&2; exit 2; }
  SEEN_LENS[$lens]=1
  LENS_LIST[$i]="$lens"
done

ROOT="$(git rev-parse --show-toplevel)" || exit 1
cd "$ROOT"
if [ -z "$RUN_DIR" ]; then
  RUN_DIR=".reviews/$(date +%Y%m%d-%H%M%S)"
  [ ! -e "$RUN_DIR" ] || RUN_DIR="$RUN_DIR-$$"
fi
if [ -d "$RUN_DIR" ] && [ -n "$(ls -A "$RUN_DIR")" ]; then
  echo "产物目录非空，拒绝复用以避免跨轮混稿: $RUN_DIR" >&2
  exit 2
fi
mkdir -p "$RUN_DIR"
RUN_DIR="$(cd "$RUN_DIR" && pwd)"
ROOT_WIN="$(cygpath -m "$ROOT")"
RUN_DIR_WIN="$(cygpath -m "$RUN_DIR")"
DIFF_FILE="$RUN_DIR/review.diff"

# 凭据红线：显式 pathspec 排除 + 生成后哨兵二次校验（精确路径边界，不误伤 config.js.example）
EXCLUDES=(
  ':(exclude)miniprogram/config.js'
  ':(exclude)miniprogram/project.config.json'
  ':(exclude)miniprogram/project.private.config.json'
  ':(exclude,glob)**/.env'
  ':(exclude,glob)**/.env.*'
  ':(exclude,glob)**/*.dump*'
  ':(exclude).reviews'
  ':(exclude).obsidiantowiki'
)
if [ "$STAGED" = "1" ]; then
  git diff --cached -- . "${EXCLUDES[@]}" > "$DIFF_FILE"
else
  git diff "$BASE" -- . "${EXCLUDES[@]}" > "$DIFF_FILE"
fi

if grep -E '^diff --git ' "$DIFF_FILE" | grep -E 'miniprogram/(config\.js|project\.config\.json|project\.private\.config\.json)( |$)|(^|/)\.env(\.[^ /]+)?( |$)|\.dump(\.[^ /]+)?( |$)'; then
  echo "ERROR: 敏感文件进入送审 diff，已中止" >&2
  exit 1
fi
if ! grep -q '^diff --git ' "$DIFF_FILE"; then
  echo "无可审变更（新文件请先 git add -N <file> 或 git add）" >&2
  exit 1
fi
UNTRACKED="$(git ls-files --others --exclude-standard -- . "${EXCLUDES[@]}")"
if [ -n "$UNTRACKED" ]; then
  echo "[review] WARN: 以下未跟踪新文件不在 git diff 中（如需送审请先 git add -N 或 git add）：" >&2
  while IFS= read -r f; do echo "  - $f" >&2; done <<< "$UNTRACKED"
fi
echo "[review] diff ready: $RUN_DIR_WIN/review.diff ($(wc -l < "$DIFF_FILE") lines)"

build_prompt() {
  local lens="$1"
  local out="$RUN_DIR/$lens.prompt.txt"
  local lens_title=""
  local lens_body=""
  case "$lens" in
    skeptic)
      lens_title="Skeptic — correctness, failure modes, and unproven assumptions"
      lens_body="Challenge correctness and completeness. Ask:
- What inputs, states, or sequences will break this?
- What error paths are unhandled or silently swallowed?
- What race conditions or ordering dependencies exist?
- What does the author believe is true that isn't proven?
- Where is \"it works on my machine\" masquerading as verification?
Focus areas for this repo: Windows Git Bash / PowerShell 5.1+7 compatibility, MSYS path translation, stdin/EOF hangs, EXIT trap exit-code masking, concurrent process cleanup, credential leakage.
Map findings to: prove-it-works, fix-root-causes, serialize-shared-state-mutations."
      ;;
    architect)
      lens_title="Architect — structural fitness, boundaries, and coupling"
      lens_body="Challenge structural fitness. Ask:
- Does the design actually serve the stated goal, or does it serve a goal the author assumed?
- Where are the coupling points that will hurt when requirements shift?
- What boundary violations exist? Where does responsibility leak between components?
- What implicit assumptions about scale, concurrency, or ordering will break first?
Focus areas for this repo: sourced bash segment variable/cwd contracts, review/verify/backup script responsibility boundaries, operational safety of scheduled backups.
Map findings to: boundary-discipline, foundational-thinking, redesign-from-first-principles."
      ;;
    minimalist)
      lens_title="Minimalist — necessity, simplicity, and speculative complexity"
      lens_body="Challenge necessity and complexity. Ask:
- What can be deleted without losing the stated goal?
- Where is the author solving problems they don't have yet?
- What abstractions exist for a single call site?
- Where is configuration or flexibility added without a concrete second use case?
- Is this the simplest possible path to the outcome, or is it the path that felt most thorough?
Map findings to: subtract-before-you-add, outcome-oriented-execution, cost-aware-delegation."
      ;;
  esac

  {
    printf 'You are an adversarial reviewer (%s).\n' "$lens_title"
    printf 'Your job is to find real problems, not validate the work. DO NOT modify, create, or delete any file.\n\n'
    printf 'Repository root: %s\n' "$ROOT_WIN"
    printf 'Diff file: %s/review.diff\n' "$RUN_DIR_WIN"
    if [ "$STAGED" = "1" ]; then
      printf 'Note: diff is from the Git index (--staged). Working tree may differ; use `git show :<path>` to inspect exact staged content.\n'
    fi
    printf '\n'
    printf '## Intent (challenge whether the diff achieves this intent well; do not argue with the intent itself)\n%s\n\n' "$INTENT"
    printf '## Your lens\n%s\n\n' "$lens_body"
    printf '## Instructions\n'
    printf '1. Review ONLY the diff at the end of this prompt and the existing repository files it touches (use read-only shell commands to inspect surrounding code/tests).\n'
    printf '2. Be specific — cite file:line and concrete failure scenarios (inputs/state -> wrong output, hang, data loss, or leak).\n'
    printf '3. Rate each finding: high (blocks ship), medium (should fix), low (worth noting).\n'
    printf '4. Write findings as a numbered markdown list. If there are no findings, state NO FINDINGS and list what you verified.\n\n'
    printf '## Diff under review\n'
    cat "$DIFF_FILE"
  } > "$out"
}

# INT/TERM 立即停止派发并回收后台 codex 子进程；EXIT 兜底回收残留后台任务
trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
trap 'trap - INT TERM EXIT; kill $(jobs -p) 2>/dev/null || true; echo "ERROR: 审查被中断" >&2; exit 130' INT TERM

run_lens() {
  local lens="$1"
  local prompt="$RUN_DIR/$lens.prompt.txt"
  local out_md="$RUN_DIR/$lens.md"
  local log="$RUN_DIR/$lens.log"
  build_prompt "$lens"

  local start_ts end_ts rc status bytes
  start_ts=$(date +%s)
  echo "[review] start lens=$lens timeout=${TIMEOUT}s"
  set +e
  timeout --kill-after=15s "${TIMEOUT}s" codex exec --skip-git-repo-check -s read-only \
    -C "$ROOT" -o "$RUN_DIR_WIN/$lens.md" - < "$prompt" > "$log" 2>&1
  rc=$?
  set -e
  end_ts=$(date +%s)

  bytes=0
  [ -f "$RUN_DIR/$lens.md" ] && bytes=$(wc -c < "$RUN_DIR/$lens.md")
  if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
    status="TIMEOUT"
  elif [ "$rc" -ne 0 ]; then
    status="FAILED"
  elif [ ! -s "$RUN_DIR/$lens.md" ] || ! grep -q '[^[:space:]]' "$RUN_DIR/$lens.md"; then
    status="EMPTY"
    rc=1
  else
    status="OK"
  fi
  printf '[review] %-12s %-8s rc=%-3s %4ss %8s bytes %s\n' \
    "$lens" "$status" "$rc" "$((end_ts - start_ts))" "$bytes" "$RUN_DIR_WIN/$lens.md"
  [ "$status" = "OK" ]
}

FAILED=0
if [ "$JOBS" = "3" ]; then
  declare -A PID_LENS=()
  for lens in "${LENS_LIST[@]}"; do
    run_lens "$lens" &
    PID_LENS[$lens]=$!
  done
  for lens in "${LENS_LIST[@]}"; do
    if wait "${PID_LENS[$lens]}"; then
      :
    else
      FAILED=1
    fi
  done
else
  for lens in "${LENS_LIST[@]}"; do
    run_lens "$lens" || FAILED=1
  done
fi

if [ "$FAILED" -ne 0 ]; then
  echo "REVIEW FAILED — 检查 $RUN_DIR_WIN 下的 .log 与产物" >&2
  exit 1
fi
echo "REVIEW COMPLETED — 产物目录: $RUN_DIR_WIN"
