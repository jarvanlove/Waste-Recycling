# -*- coding: utf-8 -*-
"""隔离临时库生命周期与昨日价目种子（必须用 server/.venv 的 Python 运行）。

子命令：
  create <state.json>           建临时库并写出 url/owner_token/owner_oid
  prepare <url>                 插入昨日价目（供涨跌对比）并把站点问一问设为纯规则（不外呼 LLM）
  drop <url> <token> <oid>      强删临时库（所有权令牌与 OID 校验）
"""
import datetime as dt
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "db"))
sys.path.insert(0, str(ROOT / "server"))

import temp_db  # noqa: E402


def main() -> None:
    cmd = sys.argv[1]
    if cmd == "create":
        url = temp_db.create_temp_db("verify")
        payload = {
            "url": url,
            "owner_token": temp_db.os.environ["TEMP_DB_OWNER_TOKEN"],
            "owner_oid": temp_db.os.environ["TEMP_DB_OWNER_OID"],
        }
        pathlib.Path(sys.argv[2]).write_text(json.dumps(payload), encoding="utf-8")
        print("TEMP_DB_READY", url.rsplit("/", 1)[-1])
    elif cmd == "prepare":
        url = sys.argv[2]
        if "waste_recycling_verify_" not in url:
            raise SystemExit("拒绝操作非 verify 临时库")
        from sqlalchemy import select, text
        from app.models.entities import Category, PriceItem, PriceList, SiteSettings
        from app.database import get_db  # noqa: F401
        from sqlalchemy.orm import Session
        from sqlalchemy import create_engine

        engine = create_engine(url)
        with Session(engine) as s:
            today = dt.date.today()
            yday = today - dt.timedelta(days=1)
            y_str = yday.isoformat()
            exists = s.scalar(select(PriceList).where(PriceList.effective_date == y_str))
            if not exists:
                pl = PriceList(effective_date=y_str)
                s.add(pl)
                s.flush()
                today_pl = s.scalar(select(PriceList).where(PriceList.effective_date == today.isoformat()))
                items = list(s.scalars(select(PriceItem).where(PriceItem.price_list_id == today_pl.id)))
                bump = {"纸板": "0.05", "塑料瓶": "0.10", "废铁": "-0.10"}
                from decimal import Decimal
                for it in items:
                    cat = s.get(Category, it.category_id)
                    delta = Decimal(bump.get(cat.name, "0"))
                    prev_val = max(Decimal("0.01"), Decimal(str(it.unit_price)) - delta)
                    s.add(PriceItem(price_list_id=pl.id, category_id=it.category_id, unit_price=prev_val, unit=it.unit))
            site_row = s.get(SiteSettings, 1)
            if site_row:
                site_row.llm_provider = "rule"
            else:
                s.add(SiteSettings(id=1, name="仓笑", llm_provider="rule"))
            s.commit()
        engine.dispose()
        print("PREPARED prev prices and rule provider")
    elif cmd == "drop":
        url, token, oid = sys.argv[2], sys.argv[3], sys.argv[4]
        name = temp_db.drop_temp_db(url, owner_token=token, owner_oid=oid)
        print("DROPPED", name)
    else:
        raise SystemExit(f"未知子命令: {cmd}")


if __name__ == "__main__":
    main()
