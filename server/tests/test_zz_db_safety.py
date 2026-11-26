from sqlalchemy import inspect

from app.database import engine


def test_migrated_schema_survives_test_run():
    """迁移已应用则业务表必须存在——模型测试绝不允许删除它们。"""
    names = set(inspect(engine).get_table_names())
    if "alembic_version" in names:
        missing = {"users", "orders"} - names
        assert not missing, f"迁移已应用但业务表缺失: {missing}"
