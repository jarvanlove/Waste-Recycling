from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import engine
from app.models.entities import Category


def _run_seed():
    from scripts.seed_categories import run

    run(with_demo_prices=False)


def test_seed_is_idempotent():
    _run_seed()
    db = Session(engine)
    try:
        count_after_first = db.scalar(select(func.count()).select_from(Category))
        _run_seed()
        count_after_second = db.scalar(select(func.count()).select_from(Category))
        assert count_after_first > 0
        assert count_after_second == count_after_first
    finally:
        db.close()


def test_seed_tree_and_pricing_type():
    _run_seed()
    db = Session(engine)
    try:
        metal = db.scalar(select(Category).where(Category.name == "金属", Category.parent_id.is_(None)))
        assert metal is not None
        copper = db.scalar(select(Category).where(Category.name == "铜", Category.parent_id == metal.id))
        assert copper is not None
        assert copper.pricing_type == "weight"
        ac = db.scalar(select(Category).where(Category.name == "旧空调"))
        assert ac is not None
        assert ac.pricing_type == "unit"
    finally:
        db.close()
