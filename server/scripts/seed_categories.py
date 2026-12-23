"""品类种子脚本：幂等（按 name+parent upsert），可重复执行。

用法：
    python scripts/seed_categories.py [--with-demo-prices]
"""

import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import engine
from app.models.entities import Category, InventoryFlow, PriceItem, PriceList

# (大类, [(细分, pricing_type)])；pricing_type: weight=按重, unit=按件
# 顺序与原型 dir-1 五大类一致：纸类 / 塑料 / 金属 / 家电 / 其他
CATEGORIES: list[tuple[str, list[tuple[str, str]]]] = [
    ("纸类", [("纸板", "weight"), ("报纸", "weight"), ("书本杂志", "weight")]),
    ("塑料", [("塑料瓶", "weight"), ("硬塑料", "weight"), ("塑料膜", "weight")]),
    ("金属", [("废铁", "weight"), ("铜", "weight"), ("铝", "weight"), ("不锈钢", "weight")]),
    ("家电", [("旧空调", "unit"), ("旧冰箱", "unit"), ("旧洗衣机", "unit"), ("旧电视", "unit")]),
    ("其他", [("废玻璃", "weight"), ("旧衣物", "weight")]),
]

# 示例价（管理端可随时调价）；key 为细分品类名
DEMO_PRICES: dict[str, str] = {
    "纸板": "0.80", "报纸": "1.00", "书本杂志": "0.60",
    "废铁": "1.50", "铜": "40.00", "铝": "12.00", "不锈钢": "5.00",
    "塑料瓶": "2.00", "硬塑料": "1.20", "塑料膜": "0.50",
    "旧空调": "150.00", "旧冰箱": "80.00", "旧洗衣机": "50.00", "旧电视": "30.00",
    "废玻璃": "0.20", "旧衣物": "0.40",
}


def _upsert_category(db: Session, name: str, parent_id: int | None, pricing_type: str, sort: int) -> Category:
    stmt = select(Category).where(Category.name == name)
    stmt = stmt.where(Category.parent_id == parent_id) if parent_id is not None else stmt.where(Category.parent_id.is_(None))
    category = db.scalar(stmt)
    if category is None:
        category = Category(name=name, parent_id=parent_id, pricing_type=pricing_type, sort=sort)
        db.add(category)
        db.flush()
    elif category.sort != sort or category.pricing_type != pricing_type:
        # 幂等 upsert 同步顺序与计价方式，重排 CATEGORIES 后重跑即可生效；
        # 0.15.0 修复轮：计价方式受存量守卫（PUT 422 同规约）——已有库存流水的品类
        # 不得被种子脚本静默改型（三镜 high：脚本绕过守卫会让结余口径错乱）
        if category.pricing_type != pricing_type:
            flow_rows = db.scalar(
                select(func.count(InventoryFlow.id)).where(InventoryFlow.category_id == category.id)
            )
            if flow_rows:
                print(
                    f"跳过改型：品类「{name}」已有 {flow_rows} 条库存流水，"
                    f"保持原计价方式（{category.pricing_type}）"
                )
                category.sort = sort
                return category
        category.sort = sort
        category.pricing_type = pricing_type
    target_unit = "台" if category.pricing_type == "unit" else "kg"
    if category.unit != target_unit:
        category.unit = target_unit
    return category


def run(with_demo_prices: bool = False) -> None:
    db = Session(engine)
    try:
        leaf_ids: dict[str, int] = {}
        leaf_types: dict[str, str] = {}
        for sort, (parent_name, children) in enumerate(CATEGORIES):
            parent = _upsert_category(db, parent_name, None, "weight", sort)
            for child_sort, (child_name, pricing_type) in enumerate(children):
                child = _upsert_category(db, child_name, parent.id, pricing_type, child_sort)
                leaf_ids[child_name] = child.id
                leaf_types[child_name] = pricing_type

        if with_demo_prices:
            today = date.today().isoformat()
            price_list = db.scalar(select(PriceList).where(PriceList.effective_date == today))
            if price_list is None:
                price_list = PriceList(effective_date=today)
                db.add(price_list)
                db.flush()
            for name, price in DEMO_PRICES.items():
                category_id = leaf_ids[name]
                item = db.scalar(
                    select(PriceItem).where(
                        PriceItem.price_list_id == price_list.id,
                        PriceItem.category_id == category_id,
                    )
                )
                if item is None:
                    db.add(PriceItem(
                        price_list_id=price_list.id,
                        category_id=category_id,
                        unit_price=Decimal(price),
                        unit="台" if leaf_types[name] == "unit" else "kg",
                    ))
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-demo-prices", action="store_true")
    args = parser.parse_args()
    run(with_demo_prices=args.with_demo_prices)
    print("seed 完成")
