# 三端测试套件：显式重置 cwd（独立 cd 必成功，避免 && 左侧失败被 set -e 吞掉）
cd "$ROOT/server"
PYTEST_XML=$(mktemp)
./.venv/Scripts/python.exe -m pytest -q --junitxml="$PYTEST_XML"
"$PY" - "$PYTEST_XML" "$ROOT/scripts/verify/pytest-test-baseline.txt" <<'PY'
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
root = ET.parse(sys.argv[1]).getroot()
namespaced_nodes = [node.tag for node in root.iter() if isinstance(node.tag, str) and node.tag.startswith("{")]
namespaced_attributes = [
    attribute
    for node in root.iter()
    for attribute in node.attrib
    if isinstance(attribute, str) and attribute.startswith("{")
]
if namespaced_nodes or namespaced_attributes:
    raise SystemExit(f"pytest JUnit 不支持 XML 命名空间，拒绝解释同名结果节点或属性：{namespaced_nodes + namespaced_attributes}")
suites = list(root.iter("testsuite"))
if root.tag not in {"testsuite", "testsuites"} or len(suites) != 1:
    raise SystemExit(f"pytest JUnit 必须且只能包含一个 testsuite，实际={len(suites)}")
suite = suites[0]
if suite is not root and (root.tag != "testsuites" or suite not in list(root)):
    raise SystemExit("pytest JUnit testsuite 只能位于根节点或 testsuites 的直接子节点")
cases = suite.findall("testcase")
if len(list(root.iter("testcase"))) != len(cases):
    raise SystemExit("pytest JUnit testcase 必须直接属于唯一 testsuite")
counts = {}
for attribute in ("tests", "skipped", "failures", "errors"):
    raw = suite.attrib.get(attribute)
    if raw is None or not raw.isdecimal():
        raise SystemExit(f"pytest JUnit 统计属性 {attribute} 缺失或不是非负整数：{raw!r}")
    counts[attribute] = int(raw)
if root.tag == "testsuites":
    root_attributes = [attribute for attribute in counts if attribute in root.attrib]
    if root_attributes:
        if len(root_attributes) != len(counts):
            raise SystemExit(f"pytest JUnit 根节点统计属性不完整：{root_attributes}")
        for attribute, expected in counts.items():
            raw = root.attrib[attribute]
            if not raw.isdecimal() or int(raw) != expected:
                raise SystemExit(f"pytest JUnit 根节点统计 {attribute} 与唯一套件不一致：{raw!r} != {expected}")
tests = counts["tests"]
skipped = counts["skipped"]
failures = counts["failures"]
errors = counts["errors"]
invalid_results = [node.tag for node in root.iter() if node.tag in {"failure", "error", "skipped"}]
executed_ids = [
    f"{case.attrib.get('classname', '')}.{case.attrib.get('name', '')}"
    for case in cases
]
executed = set(executed_ids)
baseline_ids = [line for line in Path(sys.argv[2]).read_text(encoding="utf-8").splitlines() if line]
baseline = set(baseline_ids)
if len(baseline_ids) != len(baseline):
    raise SystemExit("pytest 基线存在重复测试标识，拒绝验收")
missing_baseline = sorted(baseline - executed)
unexpected = sorted(executed - baseline)
counts = Counter(executed_ids)
duplicates = sorted(name for name, count in counts.items() if count > 1)
if tests != len(baseline) or skipped or failures or errors or invalid_results or missing_baseline or unexpected or duplicates or len(executed_ids) != tests:
    raise SystemExit(
        f"pytest 全量验收失败：tests={tests}, baseline={len(baseline)}, skipped={skipped}, failures={failures}, errors={errors}, "
        f"invalid_results={invalid_results}, missing_baseline={missing_baseline}, unexpected={unexpected}, duplicates={duplicates}, testcases={len(executed_ids)}"
    )
print(f"pytest JUnit: tests={tests}, skipped=0, full-baseline=matched")
PY
cd "$ROOT/admin"
npm test 2>&1 | grep -E "Test Files.*passed"
node "$ROOT/miniprogram/scripts/check-structure.mjs"
node "$ROOT/miniprogram/scripts/test-auth.mjs"
node "$ROOT/miniprogram/scripts/test-group-prices.mjs"
node "$ROOT/miniprogram/scripts/test-home-seq.mjs"
node "$ROOT/miniprogram/scripts/test-order-form.mjs"
node "$ROOT/miniprogram/scripts/test-order-view.mjs"
node "$ROOT/miniprogram/scripts/test-mine-view.mjs"
node "$ROOT/miniprogram/scripts/test-mine-page.mjs"
node "$ROOT/miniprogram/scripts/test-ask-page.mjs"
node "$ROOT/miniprogram/scripts/test-sell-address.mjs"
node "$ROOT/miniprogram/scripts/test-sell-prefill.mjs"
node "$ROOT/miniprogram/scripts/test-site.mjs"
