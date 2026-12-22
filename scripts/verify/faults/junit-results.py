"""Fault-inject JUnit results and verify success/failure artifact retention."""
from pathlib import Path
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

if sys.flags.optimize:
    raise SystemExit("PYTHONOPTIMIZE 会删除故障验收断言，必须取消设置")

ROOT = Path(__file__).resolve().parents[3]
segment = (ROOT / "scripts/verify/70-test-suites.sh").read_text(encoding="utf-8")
payload = segment.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
case_id = "tests.test_example.test_ok"


def check_junit(name, xml, expected_rc, marker=""):
    with tempfile.TemporaryDirectory(prefix="junit-gate-") as directory:
        directory = Path(directory)
        xml_path = directory / "result.xml"
        baseline_path = directory / "baseline.txt"
        xml_path.write_text(xml, encoding="utf-8")
        baseline_path.write_text(case_id + "\n", encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-c", payload, str(xml_path), str(baseline_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        output = result.stdout + result.stderr
        assert result.returncode == expected_rc, (name, result.returncode, output)
        if marker:
            assert marker in output, (name, marker, output)
        print(f"junit_{name}=PASS")


valid_case = f"<testcase classname='tests.test_example' name='test_ok'/>"
check_junit(
    "valid",
    f"<testsuite tests='1' skipped='0' failures='0' errors='0'>{valid_case}</testsuite>",
    0,
    "full-baseline=matched",
)
check_junit(
    "multiple_suites_rejected",
    "<testsuites><testsuite tests='0' skipped='0' failures='0' errors='0'/><testsuite tests='0' skipped='0' failures='0' errors='0'/></testsuites>",
    1,
    "只能包含一个 testsuite",
)
check_junit(
    "nested_suite_rejected",
    f"<testsuite tests='1' skipped='0' failures='0' errors='0'>{valid_case}<testsuite tests='0' skipped='0' failures='0' errors='1'/></testsuite>",
    1,
    "只能包含一个 testsuite",
)
check_junit(
    "testcase_outside_suite_rejected",
    f"<testsuites><testsuite tests='1' skipped='0' failures='0' errors='0'>{valid_case}</testsuite><testcase classname='tests.test_example' name='test_ok'/></testsuites>",
    1,
    "testcase 必须直接属于唯一 testsuite",
)
for attribute in ("tests", "skipped", "failures", "errors"):
    attributes = {"tests": "1", "skipped": "0", "failures": "0", "errors": "0"}
    del attributes[attribute]
    rendered = " ".join(f"{key}='{value}'" for key, value in attributes.items())
    check_junit(
        f"missing_{attribute}_rejected",
        f"<testsuite {rendered}>{valid_case}</testsuite>",
        1,
        "统计属性",
    )
for kind in ("failure", "error", "skipped"):
    check_junit(
        f"{kind}_child_rejected",
        f"<testsuite tests='1' skipped='0' failures='0' errors='0'><testcase classname='tests.test_example' name='test_ok'><{kind}/></testcase></testsuite>",
        1,
        "invalid_results=",
    )
    check_junit(
        f"namespaced_{kind}_rejected",
        f"<testsuite tests='1' skipped='0' failures='0' errors='0'><testcase classname='tests.test_example' name='test_ok'><{kind} xmlns='urn:junit'/></testcase></testsuite>",
        1,
        "命名空间",
    )
    check_junit(
        f"nested_{kind}_rejected",
        f"<testsuite tests='1' skipped='0' failures='0' errors='0'><testcase classname='tests.test_example' name='test_ok'><wrapper><{kind}/></wrapper></testcase></testsuite>",
        1,
        "invalid_results=",
    )
check_junit(
    "namespaced_suite_rejected",
    f"<testsuite xmlns='urn:junit' tests='1' skipped='0' failures='0' errors='0'>{valid_case}</testsuite>",
    1,
    "命名空间",
)
check_junit(
    "namespaced_testcase_rejected",
    "<testsuite tests='1' skipped='0' failures='0' errors='0'><testcase xmlns='urn:junit' classname='tests.test_example' name='test_ok'/></testsuite>",
    1,
    "命名空间",
)
check_junit(
    "namespaced_attribute_rejected",
    f"<testsuite xmlns:x='urn:test' x:failures='1' tests='1' skipped='0' failures='0' errors='0'>{valid_case}</testsuite>",
    1,
    "命名空间",
)
check_junit(
    "orphan_suite_error_rejected",
    f"<testsuite tests='1' skipped='0' failures='0' errors='0'>{valid_case}<error/></testsuite>",
    1,
    "invalid_results=",
)
check_junit(
    "root_summary_mismatch_rejected",
    f"<testsuites tests='1' skipped='0' failures='1' errors='0'><testsuite tests='1' skipped='0' failures='0' errors='0'>{valid_case}</testsuite></testsuites>",
    1,
    "根节点统计",
)
check_junit(
    "root_summary_valid",
    f"<testsuites tests='1' skipped='0' failures='0' errors='0'><testsuite tests='1' skipped='0' failures='0' errors='0'>{valid_case}</testsuite></testsuites>",
    0,
    "full-baseline=matched",
)

verify = (ROOT / "scripts/verify-orders.sh").read_text(encoding="utf-8")
cleanup_body = verify.split("cleanup() {", 1)[1].split("\ntrap cleanup EXIT", 1)[0]
bash = shutil.which("bash")
assert bash, "Git Bash is required"


entry_init_start = verify.index('SALE_JSON="" CSV_TMP=""')
entry_init_end = verify.index("PROBE_CLOSED=10", entry_init_start) + len("PROBE_CLOSED=10")
ENTRY_INITIALIZATION = verify[entry_init_start:entry_init_end]
assert len(ENTRY_INITIALIZATION.splitlines()) >= 5, ENTRY_INITIALIZATION


def check_retention(succeed, initialization=None, expect_pass=True):
    init = ENTRY_INITIALIZATION if initialization is None else initialization
    with tempfile.TemporaryDirectory(prefix="verify-artifacts-") as directory:
        directory = Path(directory)
        xml = directory / "pytest.xml"
        log = directory / "uvicorn.log"
        xml.write_text("evidence", encoding="utf-8")
        log.write_text("evidence", encoding="utf-8")
        caller_files = {}
        caller_env = {}
        for variable in (
            "SALE_JSON", "CSV_TMP", "OUT_JSON", "RETRY_JSON", "OVER_JSON",
            "IDEM_JSON", "ADDR_JSON", "ASK_JSON", "SITE_JSON", "SITE_RESTORE", "CAT_JSON",
        ):
            caller_files[variable] = directory / f"caller-{variable}"
            caller_files[variable].write_text("caller-owned", encoding="utf-8")
            caller_env[variable] = caller_files[variable].as_posix()
        script = f"""
stop_pid() {{ return 0; }}
service_probe() {{ return 10; }}
{init}
BASE=http://127.0.0.1:1
LIVE_BASE=''
TEMP_DB_URL=''
TEMP_DB_DROPPED=1
PYTEST_XML={shlex.quote(xml.as_posix())}
UV_LOG={shlex.quote(log.as_posix())}
LIVE_LOG=''
cleanup() {{{cleanup_body}
{'true' if succeed else 'false'}
cleanup
"""
        result = subprocess.run(
            [bash, "-c", script], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=10,
            env={**os.environ, **caller_env},
        )
        passed = all(path.exists() for path in caller_files.values())
        expected_rc = 0 if succeed else 1
        passed = passed and result.returncode == expected_rc
        if succeed:
            passed = passed and not xml.exists() and not log.exists() and "ORDERS SLICE VERIFICATION PASSED" in result.stdout
        else:
            passed = passed and xml.exists() and log.exists() and "保留 pytest JUnit" in result.stderr and "保留主服务日志" in result.stderr
        if expect_pass:
            assert passed, (succeed, result.stdout, result.stderr)
            print(f"verify_artifact_retention_{'success' if succeed else 'failure'}=PASS")
        else:
            assert not passed, "sentinel test did not notice missing entry initialization"
            print(f"verify_artifact_retention_sentinel_detects_broken_entry_init_{'success' if succeed else 'failure'}=PASS")


check_retention(False)
check_retention(True)
check_retention(False, initialization=ENTRY_INITIALIZATION.replace('SALE_JSON="" ', ""), expect_pass=False)


def check_unique_log_assignment(variable, relative_path):
    segment = (ROOT / relative_path).read_text(encoding="utf-8")
    assignment = re.search(rf"^\s*{variable}=.*$", segment, re.MULTILINE).group(0)
    script = f"""
set -e
{assignment}
first="$ {variable}"
printf 'first-evidence' > "$first"
{assignment}
second="$ {variable}"
printf 'second-evidence' > "$second"
[[ "$first" != "$second" ]]
[[ "$(< "$first")" == 'first-evidence' ]]
rm -f "$first" "$second"
""".replace("$ ", "$")
    result = subprocess.run(
        [bash, "-c", script], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=10,
    )
    assert result.returncode == 0, (variable, result.stdout, result.stderr)
    print(f"verify_{variable}_cross_round_unique=PASS")


check_unique_log_assignment("UV_LOG", "scripts/verify/00-infra.sh")
check_unique_log_assignment("LIVE_LOG", "scripts/verify/90-llm-live.sh")
