"""0.21.0：一次性清洗的删除集合不得吞掉任何明确保留对象。"""
import copy
import json

from clean_test_residue import PLAN_PATH, _manifest_errors


def test_cleanup_manifest_has_unique_targets_disjoint_from_preserved_rows():
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    assert _manifest_errors(plan) == []


def test_cleanup_manifest_rejects_preserved_sale_in_delete_set():
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    conflict = copy.deepcopy(plan)
    conflict["target_ids"]["sales"][0] = 27
    assert any("保留 ID 与删除清单冲突" in error for error in _manifest_errors(conflict))
