"""Round 11 red/green checks for verify credential scope and CIM PID receipts."""
from pathlib import Path
import ast
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

if sys.flags.optimize:
    raise SystemExit("PYTHONOPTIMIZE 会删除故障验收断言，必须取消设置")

ROOT = Path(__file__).resolve().parents[3]
bash = shutil.which("bash")
assert bash, "Git Bash is required"


def check_verify_credentials():
    source = (ROOT / "scripts/verify-orders.sh").read_text(encoding="utf-8")
    first_external = source.index('ROOT="$(git rev-parse --show-toplevel)"')
    for guard in (
        "set +a",
        "unset TEMP_DB_URL TEMP_DB_OWNER_TOKEN TEMP_DB_OWNER_OID",
        "set +x",
        "unset PYTHONOPTIMIZE PYTEST_ADDOPTS",
    ):
        assert source.index(guard) < first_external, f"entry guard runs after first external program: {guard}"
    print("verify_entry_guards_before_first_external=PASS")

    entry_guards = source.split('ROOT="$(git rev-parse --show-toplevel)"', 1)[0]
    initialization = source.split("CREATE_OUTPUT=", 1)[1].split("VERIFY_SITE_MARK=", 1)[0]
    initialization = "CREATE_OUTPUT=" + initialization
    cleanup_body = source.split("cleanup() {", 1)[1].split("\ntrap cleanup EXIT", 1)[0]
    drop_invocation = 'exec "$PY" "$ROOT/scripts/db/temp_db.py" drop'
    assert drop_invocation in cleanup_body
    with tempfile.TemporaryDirectory(prefix="verify-credential-scope-") as directory:
        directory = Path(directory)
        driver = directory / "python_driver.py"
        python_stub = directory / "python-stub.sh"
        receipt = directory / "process-records.jsonl"
        driver.write_text(
            "import json\nimport os\nfrom pathlib import Path\nimport sys\n"
            f"receipt = Path({str(receipt)!r})\n"
            "record = {'argv': sys.argv[1:], 'env': {key: os.environ.get(key) "
            "for key in ('TEMP_DB_URL', 'TEMP_DB_OWNER_TOKEN', 'TEMP_DB_OWNER_OID')}}\n"
            "with receipt.open('a', encoding='utf-8') as stream:\n"
            "    stream.write(json.dumps(record) + '\\n')\n"
            "if sys.argv[-3:] == ['create', '--prefix', 'verify']:\n"
            "    sys.stdout.buffer.write(b'postgresql://verify-private\\nfrozen-token\\n12345\\n')\n"
            "elif sys.argv[-1] != 'drop':\n"
            "    raise SystemExit('unexpected Python argv: ' + repr(sys.argv))\n",
            encoding="utf-8",
        )
        python_stub.write_text(
            "#!/usr/bin/env bash\n"
            f"exec {shlex.quote(Path(sys.executable).as_posix())} {shlex.quote(driver.as_posix())} \"$@\"\n",
            encoding="utf-8", newline="\n",
        )
        python_stub.chmod(0o755)
        script = f"""
{entry_guards}
TEMP_DB_URL='' TEMP_DB_DROPPED=0
PY={shlex.quote(python_stub.as_posix())}
ROOT={shlex.quote(ROOT.as_posix())}
{initialization}
UV_PID='' LIVE_PID='' LIVE_BASE='' BASE=http://127.0.0.1:1 PROBE_CLOSED=10
SALE_JSON='' CSV_TMP='' OUT_JSON='' RETRY_JSON='' OVER_JSON='' IDEM_JSON='' ADDR_JSON='' ASK_JSON='' SITE_JSON='' SITE_RESTORE='' CAT_JSON=''
UV_LOG='' LIVE_LOG='' PYTEST_XML=''
stop_pid() {{ return 0; }}
service_probe() {{ return 10; }}
{shlex.quote(Path(bash).as_posix())} -c '[[ -z "${{TEMP_DB_URL+x}}" && -z "${{TEMP_DB_OWNER_TOKEN+x}}" && -z "${{TEMP_DB_OWNER_OID+x}}" ]]'
cleanup() {{{cleanup_body}
cleanup
"""
        result = subprocess.run(
            [bash, "-a", "-c", script], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=15,
            env={
                **os.environ,
                "TEMP_DB_URL": "caller-url-must-not-leak",
                "TEMP_DB_OWNER_TOKEN": "caller-token-must-not-leak",
                "TEMP_DB_OWNER_OID": "caller-oid-must-not-leak",
            },
        )
        assert result.returncode == 0, (result.stdout, result.stderr)
        records = [json.loads(line) for line in receipt.read_text(encoding="utf-8").splitlines()]
        assert len(records) == 2, records
        create_record, drop_record = records
        assert all(value is None for value in create_record["env"].values()), create_record
        assert drop_record["env"] == {
            "TEMP_DB_URL": "postgresql://verify-private",
            "TEMP_DB_OWNER_TOKEN": "frozen-token",
            "TEMP_DB_OWNER_OID": "12345",
        }, drop_record
        assert drop_record["argv"] == [(ROOT / "scripts/db/temp_db.py").as_posix(), "drop"], drop_record
        assert not any(
            secret in argument
            for argument in drop_record["argv"]
            for secret in ("postgresql://verify-private", "frozen-token", "12345")
        ), drop_record
    print("verify_delete_credentials_private_until_drop=PASS")
    print("verify_final_drop_argv_has_no_credentials=PASS")


def load_related_pids(outputs):
    source = (ROOT / "scripts/verify/faults/backup-concurrency.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "related_pids")
    namespace = {"re": __import__("re")}

    class Result:
        def __init__(self, stdout):
            self.stdout = stdout

    class Subprocess:
        @staticmethod
        def run(*args, **kwargs):
            return Result(outputs.pop(0))

    namespace["subprocess"] = Subprocess
    exec(compile(ast.Module(body=[function], type_ignores=[]), "<related_pids>", "exec"), namespace)
    return namespace["related_pids"]


def check_cim_pid_receipts():
    invalid_outputs = [
        "RELATED_QUERY_OK=1\nPID_UNAVAILABLE\n",
        "RELATED_QUERY_OK=1\n0\n",
        "RELATED_QUERY_OK=1\n-42\n",
        "RELATED_QUERY_OK=1\n1.5\n",
        "RELATED_QUERY_OK=2\n42\n42\n",
        "RELATED_QUERY_OK=1\n4294967296\n",
    ]
    for output in invalid_outputs:
        try:
            load_related_pids([output])("unused")
        except RuntimeError:
            pass
        else:
            raise AssertionError(f"invalid CIM PID receipt accepted: {output!r}")
    assert load_related_pids(["RELATED_QUERY_OK=0\n"])("unused") == set()
    assert load_related_pids(["RELATED_QUERY_OK=2\n42\n43\n"])("unused") == {42, 43}
    print("cim_pid_receipts_strict=PASS")


def check_optimization_guards():
    for path in sorted((ROOT / "scripts/verify/faults").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        guards = [
            index for index, node in enumerate(tree.body)
            if isinstance(node, ast.If) and "sys.flags.optimize" in ast.unparse(node.test)
        ]
        assert guards, f"missing PYTHONOPTIMIZE fail-closed guard: {path.name}"
        result = subprocess.run(
            [sys.executable, str(path)], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=10,
            env={**os.environ, "PYTHONOPTIMIZE": "1"},
        )
        assert result.returncode != 0 and "PYTHONOPTIMIZE" in result.stderr, (path.name, result.stdout, result.stderr)
        print(f"fault_harness_optimization_guard={path.name}:PASS")


def check_fault_repo_roots_and_early_scrub():
    faults_dir = ROOT / "scripts/verify/faults"
    for path in sorted(faults_dir.glob("*.py")):
        text_src = path.read_text(encoding="utf-8")
        tree = ast.parse(text_src)
        roots = [
            node for node in tree.body
            if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "ROOT" for t in node.targets)
        ]
        assert len(roots) <= 1, f"{path.name} must define ROOT at most once"
        if roots:
            assert ast.unparse(roots[0].value) == "Path(__file__).resolve().parents[3]", (
                path.name, ast.unparse(roots[0].value),
            )
        workspace_needle = "Cursor" + "WorkSpace"
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert workspace_needle not in node.value, f"hardcoded workspace path in {path.name}"
    source = (faults_dir / "backup-concurrency.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    first_try = next(i for i, node in enumerate(tree.body) if isinstance(node, ast.Try))
    prefix_nodes = tree.body[:first_try]
    top_level_nodes = [n for n in prefix_nodes if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    assert not any(
        isinstance(node, ast.Call)
        and ((isinstance(node.func, ast.Attribute) and node.func.attr in {"run", "Popen", "call", "check_call", "check_output"}) or isinstance(node.func, ast.Name) and node.func.id == "system")
        for node in ast.walk(ast.Module(body=top_level_nodes, type_ignores=[]))
    ), "external child process is started before backup-concurrency try block"
    prefix_code = f"__file__ = {str(faults_dir / 'backup-concurrency.py')!r}\n" + "\n".join(ast.unparse(node) for node in prefix_nodes)
    probe = (
        prefix_code
        + "\nimport subprocess as sp\n"
        + "\ncode = \"import os,sys; sys.stdout.write(str([k for k in ('TEMP_DB_URL','TEMP_DB_OWNER_TOKEN','TEMP_DB_OWNER_OID') if k in os.environ]))\"\n"
        + "\nout = sp.run([sys.executable, '-c', code], capture_output=True, text=True, check=True).stdout\n"
        + "\nassert out == '[]', out\nprint('FIRST_CHILD_ENV_CLEAN')\n"
    )
    temp_root = Path(tempfile.gettempdir())
    temp_before = set(temp_root.glob("backup-concurrency-*"))
    result = subprocess.run(
        [sys.executable, "-c", probe], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=60,
        env={
            **os.environ,
            "TEMP_DB_URL": "caller-url-must-not-reach-first-child",
            "TEMP_DB_OWNER_TOKEN": "caller-token-must-not-reach-first-child",
            "TEMP_DB_OWNER_OID": "caller-oid-must-not-reach-first-child",
        },
    )
    assert result.returncode == 0 and "FIRST_CHILD_ENV_CLEAN" in result.stdout, (result.stdout, result.stderr)
    temp_after = set(temp_root.glob("backup-concurrency-*"))
    assert temp_after == temp_before, f"prefix execution leaked temp directories: {temp_after - temp_before}"
    print("fault_scripts_repo_relative_and_concurrency_first_child_scrubbed=PASS")


def check_run_injected_timeout_resilience():
    import time as real_time
    import types
    import uuid as real_uuid
    sys.path.insert(0, str(ROOT / "scripts/db"))
    import temp_db as real_temp_db

    class FakeTimeoutExpired(Exception):
        def __init__(self, cmd, timeout):
            super().__init__(str(cmd))

    class FakeJob:
        def __init__(self, mode, process):
            self.mode = mode
            self.process = process
            self.terminated = False
            self.closed = False

        def active_pids(self):
            if self.mode == "job_stuck" and self.terminated:
                return [self.process.pid, 9999]
            return [] if self.process.returncode is not None else [self.process.pid]

        def terminate(self):
            self.terminated = True
            if self.mode != "job_stuck":
                self.process.returncode = -9

        def close(self):
            self.closed = True

    def fake_reap_job(job, root_pid):
        pids = job.active_pids()
        if pids:
            job.terminate()
        pids = job.active_pids()
        if pids:
            raise real_temp_db.ProcessTreeCleanupError(f"job still has processes: {pids}")
        return True

    def make_proc_factory(mode, out_bytes=b"TEST_SNAPSHOT_PID=4321\n"):
        class FakeProc:
            def __init__(self, out_f, err_f):
                self.pid = 4321
                self.out_f, self.err_f = out_f, err_f
                self.returncode = None
                self.waits = 0

            def wait(self, timeout=None):
                self.waits += 1
                if mode in ("timeout", "job_stuck") and self.waits == 1:
                    self.out_f.write(out_bytes)
                    self.out_f.flush()
                    raise subprocess.TimeoutExpired(["pwsh"], timeout)
                if self.returncode is None:
                    self.returncode = -9 if mode in ("timeout", "job_stuck") else 0
                return self.returncode

            def poll(self):
                return self.returncode

        return FakeProc

    def build_runner(transform, mode, fake_jobs=True):
        text_src = source_text(transform)
        tree = ast.parse(text_src)
        fdefs = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in {"_decode_console", "run_injected"}
        ]
        assert len(fdefs) == 2

        class FakeSubprocess:
            TimeoutExpired = subprocess.TimeoutExpired

            @staticmethod
            def Popen(args, stdout=None, stderr=None, **kwargs):
                # Gate command must wrap the original command; prove original argv preserved after gate script.
                assert "-c" in args and str(real_temp_db._WINDOWS_LAUNCH_GATE) in args, args
                return make_proc_factory(mode)(stdout, stderr)

        class FakeTempDbMod:
            _WINDOWS_LAUNCH_GATE = real_temp_db._WINDOWS_LAUNCH_GATE
            ProcessTreeCleanupError = real_temp_db.ProcessTreeCleanupError

            @staticmethod
            def _WindowsJob(process):
                return FakeJob(mode, process)

            _reap_windows_job = staticmethod(fake_reap_job)

        reasons = set()
        namespace = {
            "subprocess": FakeSubprocess if fake_jobs else subprocess,
            "tempfile": tempfile,
            "os": os,
            "shutil": shutil,
            "sys": sys,
            "uuid": real_uuid,
            "Path": Path,
            "temp_db": FakeTempDbMod if fake_jobs else real_temp_db,
            "_drop_forbidden_reasons": reasons,
        }
        exec(compile(ast.Module(body=fdefs, type_ignores=[]), "<run_injected>", "exec"), namespace)
        return namespace["run_injected"], reasons

    source_cache = (ROOT / "scripts/verify/faults/backup-cleanup-failure.py").read_text(encoding="utf-8")

    def source_text(transform):
        return transform(source_cache) if transform is not None else source_cache

    def expect_raise(fn):
        raised = False
        try:
            fn()
        except Exception:
            raised = True
        assert raised, "expected run_injected to raise"

    def verify(transform):
        # 1. Normal completion: tree proven -> run_key removed, rc preserved.
        runner_ok, reasons_ok = build_runner(transform, "ok")
        rc, out, err, to = runner_ok(["pwsh"], 5, {})
        assert rc == 0 and not to and not reasons_ok, (rc, out, err, reasons_ok)
        # 2. Timeout with Job tree proven empty and output readable: non-zero + KILLED marker + no lingering forbid key.
        runner_a, reasons_a = build_runner(transform, "timeout")
        rc_a, out_a, err_a, to_a = runner_a(["pwsh"], 1, {})
        assert to_a and rc_a != 0 and "TEST_TIMEOUT_KILLED=1" in err_a and "TEST_SNAPSHOT_PID=4321" in out_a, (
            rc_a, out_a, err_a
        )
        assert not reasons_a, f"proven-empty Job must release drop-forbidden key: {reasons_a}"

    verify(None)

    # Negative controls: dropping run_key guard on exceptions or dropping discard on success must fail verify or leave forbidden keys.
    # Explicit unproven-tree and read-failure cases:
    runner_stuck, reasons_stuck = build_runner(None, "job_stuck")
    expect_raise(lambda: runner_stuck(["pwsh"], 1, {}))
    assert reasons_stuck, "unproven Job tree must keep run_key in _drop_forbidden_reasons"

    # Read failure after Job proven empty (e.g. PermissionError on output file): must still keep run_key -> DROP blocked.
    def fail_read(text):
        anchor = "        stdout = _decode_console(out_path.read_bytes())"
        assert anchor in text
        return text.replace(anchor, "        raise PermissionError('simulated locked log file')", 1)

    runner_read_fail, reasons_read_fail = build_runner(fail_read, "ok")
    expect_raise(lambda: runner_read_fail(["pwsh"], 5, {}))
    assert reasons_read_fail, "output read failure after Job close must keep run_key in _drop_forbidden_reasons"

    # Mutation of default-deny behavior (moving discard into a position reached on read failure, or stripping add) must be caught.
    mut_discard_before_read = source_cache.replace(
        "        stdout = _decode_console(out_path.read_bytes())",
        "        _drop_forbidden_reasons.discard(run_key)\n        stdout = _decode_console(out_path.read_bytes())",
        1,
    )
    assert mut_discard_before_read != source_cache

    mutant_keys = set()
    fail_read_text = mut_discard_before_read.replace("        stdout = _decode_console(out_path.read_bytes())", "        raise PermissionError('x')", 1)
    assert fail_read_text != mut_discard_before_read
    mt = ast.parse(fail_read_text)
    fdefs_m = [n for n in mt.body if isinstance(n, ast.FunctionDef) and n.name in {"_decode_console", "run_injected"}]
    m_ns = {
        "subprocess": subprocess, "tempfile": tempfile, "os": os, "shutil": shutil, "sys": sys, "uuid": real_uuid,
        "Path": Path, "temp_db": real_temp_db, "_drop_forbidden_reasons": mutant_keys,
    }
    exec(compile(ast.Module(body=fdefs_m, type_ignores=[]), "<mut2>", "exec"), m_ns)
    try:
        m_ns["run_injected"]([sys.executable, "-c", "pass"], 10, dict(os.environ))
    except PermissionError:
        pass
    assert not mutant_keys, "early-discard mutant must clear forbidden keys on read failure (demonstrating mutant is real and caught by reasons_read_fail check)"

    # Real Windows Job integration (no mocks): child writes identity, spawns a sleeping grandchild, then sleeps; 3s timeout must kill BOTH.
    real_reasons = set()
    real_ns = {
        "subprocess": subprocess, "tempfile": tempfile, "os": os, "shutil": shutil, "sys": sys, "uuid": real_uuid,
        "Path": Path, "temp_db": real_temp_db, "_drop_forbidden_reasons": real_reasons,
    }
    tree_r = ast.parse(source_cache)
    fdefs_r = [n for n in tree_r.body if isinstance(n, ast.FunctionDef) and n.name in {"_decode_console", "run_injected"}]
    exec(compile(ast.Module(body=fdefs_r, type_ignores=[]), "<run_injected_real>", "exec"), real_ns)
    rc_r, out_r, err_r, to_r = real_ns["run_injected"](
        ["powershell.exe", "-NoProfile", "-Command",
         "Write-Output 'TEST_REAL_IDENTITY=777'; [Console]::Out.Flush(); "
         "$g = Start-Process powershell.exe -ArgumentList '-NoProfile -Command Start-Sleep -Seconds 25' -PassThru -WindowStyle Hidden; "
         "Write-Output ('TEST_GRANDCHILD_PID=' + $g.Id); [Console]::Out.Flush(); Start-Sleep -Seconds 30"],
        3, dict(os.environ),
    )
    import re as _re
    gm = _re.search(r"TEST_GRANDCHILD_PID=(\d+)", out_r)
    assert to_r and rc_r != 0 and "TEST_REAL_IDENTITY=777" in out_r and "TEST_TIMEOUT_KILLED=1" in err_r and gm, (
        rc_r, out_r, err_r,
    )
    assert not real_reasons, f"real Job cleanup must clear forbidden reasons: {real_reasons}"
    gpid = int(gm.group(1))
    alive_check = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command",
         f"if ($null -eq (Get-Process -Id {gpid} -ErrorAction SilentlyContinue)) {{ 'GRANDCHILD_GONE' }} else {{ 'GRANDCHILD_ALIVE' }}"],
        capture_output=True, text=True, timeout=15,
    )
    assert "GRANDCHILD_GONE" in alive_check.stdout and "GRANDCHILD_ALIVE" not in alive_check.stdout, alive_check.stdout
    print("run_injected_job_object_timeout_reaps_tree_and_default_deny=PASS (real_grandchild_killed=True, unproven_blocks_drop=True)")


def check_stop_owned_psql_exact_identity_once():
    source_path = ROOT / "scripts/verify/faults/backup-cleanup-failure.py"

    def load_fn(sub_impl, transform=None):
        text = source_path.read_text(encoding="utf-8")
        if transform is not None:
            text = transform(text)
        tree = ast.parse(text)
        nodes = [
            n for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "stop_owned_psql"
        ]
        reasons = set()
        ns = {"subprocess": sub_impl, "print": lambda *a, **k: None, "_drop_forbidden_reasons": reasons, "_psql_reap_done": set()}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "<stop_owned_psql>", "exec"), ns)
        return ns["stop_owned_psql"], reasons

    calls = []

    class OkSub:
        TimeoutExpired = subprocess.TimeoutExpired

        @staticmethod
        def run(args, **kwargs):
            calls.append(args)
            class R:
                returncode = 0
                stdout = "OWNED_PSQL_STOPPED\n"
                stderr = ""
            return R()

    fn, reasons = load_fn(OkSub)
    missing_ticks_refused = False
    try:
        fn(1234, r"C:\pg\bin\psql.exe", None)
    except RuntimeError:
        missing_ticks_refused = True
    assert missing_ticks_refused and reasons, "missing frozen ticks must block DROP and refuse stop"

    calls.clear()
    fn(1234, r"C:\pg\bin\psql.exe", 639335206021060920)
    fn(1234, r"C:\pg\bin\psql.exe", 639335206021060920)
    same_instance_calls = len(calls)
    fn(1234, r"C:\pg\bin\psql.exe", 639335206021069999)
    total_calls = len(calls)
    cmdline = calls[0][-1] if calls else ""
    assert same_instance_calls == 1 and total_calls == 2 and "639335206021060920" in cmdline, (
        same_instance_calls, total_calls,
    )
    for token in ("OpenProcess", "GetProcessTimes", "QueryFullProcessImageNameW", "TerminateProcess", "CloseHandle"):
        assert token in cmdline, f"missing handle-bound API {token}"
    assert "Stop-Process -Id" not in cmdline and "GetProcessById" not in cmdline, cmdline

    def strip_guards(text):
        anchor = "    if reap_key in _psql_reap_done:\n        return\n"
        assert anchor in text
        return text.replace(anchor, "", 1)

    # Negative control: removing once-only dedup causes duplicate calls.
    fn_mut, _ = load_fn(OkSub, strip_guards)
    before = len(calls)
    fn_mut(5555, r"C:\pg\bin\psql.exe", 111)
    fn_mut(5555, r"C:\pg\bin\psql.exe", 111)
    assert len(calls) - before == 2, "strip_guards mutant should issue duplicate calls"

    # PID reuse: REFUSED_TICKS_MISMATCH rc=0 proves our original exited -> no raise, no forbid reason left.
    class RefusedSub:
        @staticmethod
        def run(args, **kwargs):
            class R:
                returncode = 0
                stdout = "OWNED_PSQL_REFUSED_TICKS_MISMATCH ticks=999\n"
                stderr = ""
            return R()
    fn_ref, reasons_ref = load_fn(RefusedSub)
    fn_ref(20752, r"C:\pg\bin\psql.exe", 639335206021060920)
    assert not reasons_ref, "PID reuse with explicit ticks mismatch receipt must not block DROP"

    # rc!=0 kill failure -> raise + forbid DROP.
    class FailKillSub:
        @staticmethod
        def run(args, **kwargs):
            class R:
                returncode = 1
                stdout = ""
                stderr = "OpenProcess failed win32=5"
            return R()
    fn_fk, reasons_fk = load_fn(FailKillSub)
    try:
        fn_fk(20753, r"C:\pg\bin\psql.exe", 639335206021060920)
        fk_raised = False
    except RuntimeError:
        fk_raised = True
    assert fk_raised and reasons_fk, "live owned psql kill failure must block DROP"

    # subprocess.run raising (TimeoutExpired/OSError) -> raise + forbid DROP retained (S3/A3).
    class RaiseSub:
        @staticmethod
        def run(args, **kwargs):
            raise subprocess.TimeoutExpired(cmd=args, timeout=30)
    fn_rs, reasons_rs = load_fn(RaiseSub)
    try:
        fn_rs(20754, r"C:\pg\bin\psql.exe", 639335206021060920)
        rs_raised = False
    except RuntimeError:
        rs_raised = True
    assert rs_raised and reasons_rs, "subprocess.run exception must retain psql forbid-drop key"

    # rc=0 with empty or unknown stdout (identity unconfirmed) -> raise + forbid DROP retained (M2).
    class EmptySub:
        @staticmethod
        def run(args, **kwargs):
            class R:
                returncode = 0
                stdout = ""
                stderr = ""
            return R()
    fn_es, reasons_es = load_fn(EmptySub)
    try:
        fn_es(20755, r"C:\pg\bin\psql.exe", 639335206021060920)
        es_raised = False
    except RuntimeError:
        es_raised = True
    assert es_raised and reasons_es, "unknown/empty psql stop receipt must block DROP"
    print("stop_owned_psql_kernel_handle_receipts_and_default_deny=PASS (handle_bound=True, unknown_blocks_drop=True, timeout_blocks_drop=True)")


def check_fault_drop_refused_on_unconfirmed_tree_or_drop_failure():
    source_path = ROOT / "scripts/verify/faults/backup-cleanup-failure.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    wanted_assigns = {"_fault_db_dropped", "_drop_forbidden_reasons"}
    nodes = [
        n for n in tree.body
        if (isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id in wanted_assigns for x in n.targets))
        or (isinstance(n, ast.FunctionDef) and n.name == "_drop_fault_db")
    ]
    assert any(isinstance(n, ast.FunctionDef) and n.name == "_drop_fault_db" for n in nodes), "_drop_fault_db missing"

    class FakeTempDb:
        def __init__(self, fail=False):
            self.calls = 0
            self.fail = fail
        def drop_temp_db(self, url, token, oid):
            self.calls += 1
            if self.fail:
                raise RuntimeError("simulated drop failure")

    ns = {
        "temp_db": FakeTempDb(fail=True),
        "fault_db_url": "postgresql+psycopg://u:p@127.0.0.1:5432/waste_recycling_verify_x",
        "fault_db_token": "tok",
        "fault_db_oid": 123,
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<_drop_fault_db>", "exec"), ns)
    # Case 1: drop_temp_db raises -> _fault_db_dropped must stay False and exception must propagate (no false rc=0).
    raised = False
    try:
        ns["_drop_fault_db"]()
    except RuntimeError:
        raised = True
    assert raised and ns["_fault_db_dropped"] is False and ns["temp_db"].calls == 1, (raised, ns["_fault_db_dropped"])

    # Case 2: unconfirmed process tree present -> DROP must NOT be attempted at all.
    ns2 = dict(ns)
    fake_ok = FakeTempDb(fail=False)
    ns2["temp_db"] = fake_ok
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<_drop_fault_db2>", "exec"), ns2)
    ns2["_drop_forbidden_reasons"].add("pid:4321")
    refused = False
    try:
        ns2["_drop_fault_db"]()
    except RuntimeError:
        refused = True
    assert refused and fake_ok.calls == 0 and ns2["_fault_db_dropped"] is False, (refused, fake_ok.calls)

    # Case 3: normal path drops once and only then marks dropped.
    ns2["_drop_forbidden_reasons"].clear()
    ns2["_drop_fault_db"]()
    ns2["_drop_fault_db"]()
    assert fake_ok.calls == 1 and ns2["_fault_db_dropped"] is True, (fake_ok.calls, ns2["_fault_db_dropped"])
    print("fault_drop_refused_on_unconfirmed_tree_and_drop_failure_propagates=PASS")

def check_stop_related_non_descendant_blocks_drop():
    source_path = ROOT / "scripts/verify/faults/backup-concurrency.py"

    def run_case(mutate_predicate):
        text = source_path.read_text(encoding="utf-8")
        if mutate_predicate:
            marker = "wait_for(lambda: not related_pids(database_name), 15,"
            assert marker in text
            text = text.replace(marker, "wait_for(lambda: not (related_pids(database_name) & targets), 15,", 1)
        tree = ast.parse(text)
        fdef = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "stop_related_processes")
        kills = []
        alive = {101, 555}
        related_calls = [0]

        class FakeProc:
            def __init__(self, pid):
                self.pid = pid

        class FakeSubprocess:
            @staticmethod
            def run(args, **kwargs):
                target = int(args[2])
                kills.append(target)
                alive.discard(target)

                class R:
                    returncode = 0
                return R()

        def fake_related(db):
            related_calls[0] += 1
            # non-descendant 555 never dies; owned descendant 101 disappears once killed
            return set(alive)

        def fake_wait_for(predicate, seconds, label):
            for _ in range(3):
                if predicate():
                    return
            raise RuntimeError(f"timeout: {label}")

        namespace = {
            "processes": [FakeProc(100)],
            "descendant_pids": lambda roots: {100, 101},
            "related_pids": fake_related,
            "wait_for": fake_wait_for,
            "subprocess": FakeSubprocess,
        }
        exec(compile(ast.Module(body=[fdef], type_ignores=[]), "<stop_related_processes>", "exec"), namespace)
        try:
            namespace["stop_related_processes"]("waste_recycling_verify_fake")
        except RuntimeError:
            refused = True
        else:
            refused = False
        return kills, refused

    kills, refused = run_case(False)
    assert 555 not in kills and 101 in kills and refused, (kills, refused)
    old_kills, old_refused = run_case(True)
    assert not old_refused, "negative control (old owned-only predicate) should have passed without waiting for non-descendant"
    print("concurrency_non_descendant_never_killed_and_blocks_drop_until_exit=PASS (old_predicate_negative_control=True)")


check_optimization_guards()
check_cim_pid_receipts()
check_verify_credentials()
check_fault_repo_roots_and_early_scrub()
check_run_injected_timeout_resilience()
check_stop_related_non_descendant_blocks_drop()
check_stop_owned_psql_exact_identity_once()
check_fault_drop_refused_on_unconfirmed_tree_or_drop_failure()
