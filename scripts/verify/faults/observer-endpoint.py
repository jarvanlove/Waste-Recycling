"""Round 11 observer/cancel endpoint binding checks without touching PostgreSQL."""
from pathlib import Path
import ast
import re
import sys
from types import SimpleNamespace

if sys.flags.optimize:
    raise SystemExit("PYTHONOPTIMIZE 会删除故障验收断言，必须取消设置")

from sqlalchemy.engine import make_url
from sqlalchemy import text

SOURCE = Path(__file__).resolve().parent / "backup-cleanup-failure.py"
source = SOURCE.read_text(encoding="utf-8")
tree = ast.parse(source)
assignment = next(
    node for node in ast.walk(tree)
    if isinstance(node, ast.Assign)
    and any(isinstance(target, ast.Name) and target.id == "observer_url" for target in node.targets)
)
namespace = {
    "fault_base_url": make_url("postgresql+psycopg://waste:waste@localhost/waste_recycling?hostaddr=203.0.113.99&service=wrong&sslmode=disable"),
    "fault_db_name": "waste_recycling_verify_observer_test",
    "server_address": "127.0.0.1",
    "server_port": 5432,
}
exec(compile(ast.Module(body=[assignment], type_ignores=[]), "<observer_url>", "exec"), namespace)
observer_url = namespace["observer_url"]
assert observer_url.host == "127.0.0.1" and observer_url.port == 5432 and observer_url.database == "waste_recycling_verify_observer_test", observer_url
assert "hostaddr" not in observer_url.query and "service" not in observer_url.query, observer_url.query
assert observer_url.query.get("sslmode") == "disable"

functions = [
    node for node in tree.body
    if isinstance(node, ast.FunctionDef) and node.name in {"snapshot_rows", "cancel_owned_rows", "_verify_frozen_identity"}
]
namespace = {"text": text}
exec(compile(ast.Module(body=functions, type_ignores=[]), "<observer_functions>", "exec"), namespace)

class Result:
    def __init__(self, identity):
        self.identity = identity
    def scalar_one(self):
        return self.identity[0]
    def one(self):
        return self.identity
    def all(self):
        return []

class Connection:
    def __init__(self):
        self.statements = []
    def execute(self, statement, parameters=None):
        self.statements.append(str(statement))
        return Result(("7532417587154641800", "127.0.0.1", 5432))

class Context:
    def __init__(self, connection):
        self.connection = connection
    def __enter__(self):
        return self.connection
    def __exit__(self, *args):
        return False

class Engine:
    def __init__(self):
        self.connection = Connection()
    def connect(self):
        return Context(self.connection)
    def begin(self):
        return Context(self.connection)

engine = Engine()
owned_row = SimpleNamespace(pid=42, application_name="owned-app")
namespace["snapshot_rows"](engine, "owned-app", 42, "7532417587154641800", "127.0.0.1", 5432)
namespace["cancel_owned_rows"](engine, [owned_row], "7532417587154641800", "127.0.0.1", 5432)
assert sum("pg_cancel_backend" in statement for statement in engine.connection.statements) == 1
for statement in engine.connection.statements:
    if "pg_control_system" in statement:
        assert "inet_server_addr()" in statement and "inet_server_port()" in statement, statement
for wrong_identifier, wrong_address, wrong_port in (
    ("9999999999999999999", "127.0.0.1", 5432),
    ("7532417587154641800", "127.0.0.2", 5432),
    ("7532417587154641800", "127.0.0.1", 5433),
):
    wrong_engine = Engine()
    try:
        namespace["cancel_owned_rows"](wrong_engine, [owned_row], wrong_identifier, wrong_address, wrong_port)
    except RuntimeError:
        pass
    else:
        raise AssertionError("wrong endpoint reached the cancel path")
    assert not any("pg_cancel_backend" in statement for statement in wrong_engine.connection.statements)
print("observer_and_cancel_frozen_endpoint_binding=PASS")
