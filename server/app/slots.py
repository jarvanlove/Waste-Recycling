"""预约时段解析与真实时间校验（下单与改期共用）。"""
from datetime import date, datetime, time, timedelta

from fastapi import HTTPException

from app.constants import ALLOWED_SLOTS, LEGACY_SLOT_PATTERN

_CANONICAL_START_HOUR = {"09:00–12:00": 9, "14:00–17:00": 14, "18:00–20:00": 18}


def canonical_slot(raw: str | None) -> str | None:
    if not raw:
        return None
    v = raw.strip().replace("-", "–").replace(" ", "")
    if v in ALLOWED_SLOTS:
        return v
    if v.startswith("9:00–"):
        v = "0" + v
    return v if v in ALLOWED_SLOTS else None


def _legacy_start_hour(text: str) -> int | None:
    m = LEGACY_SLOT_PATTERN.search(text)
    if not m:
        return None
    head = m.group(0).split("-")[0].split("–")[0].strip()
    return int(head.split(":")[0])


def _legacy_day_offset(text: str, today: date) -> date | None:
    if "后天" in text:
        return today + timedelta(days=2)
    if "明天" in text:
        return today + timedelta(days=1)
    if "今天" in text or "今日" in text:
        return today
    import re
    m = re.search(r"(\d{1,2})月(\d{1,2})日", text)
    if m:
        mm, dd = int(m.group(1)), int(m.group(2))
        try:
            cand = date(today.year, mm, dd)
            if (cand - today).days < -180:
                cand = date(today.year + 1, mm, dd)
            return cand
        except ValueError:
            return None
    return None


def resolve_slot(
    time_slot: str | None,
    slot_date: str | None,
    now: datetime | None = None,
) -> tuple[str, str | None]:
    """返回 (落库 time_slot, 落库 slot_date)。

    - 给出 slot_date：time_slot 必须在三档白名单内且开始时间晚于当前时间。
    - 仅传旧格式 time_slot：须包含白名单时间档（支持 今天/明天/后天/M月D日 前缀）且开始时间未过。
    """
    now = now or datetime.now()
    raw_slot = (time_slot or "").strip()
    if slot_date is not None:
        try:
            d = date.fromisoformat(slot_date)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="预约日期格式应为 YYYY-MM-DD") from exc
        label = canonical_slot(raw_slot)
        if label is None:
            raise HTTPException(status_code=422, detail="预约时段请选 09:00–12:00、14:00–17:00 或 18:00–20:00")
        start = datetime.combine(d, time(hour=_CANONICAL_START_HOUR[label]))
        if start <= now:
            raise HTTPException(status_code=422, detail="该时段已过，请选择其他时间")
        return label, d.isoformat()

    if not raw_slot:
        raise HTTPException(status_code=422, detail="预约时段不能为空")
    label = canonical_slot(raw_slot)
    if label is not None:
        start_h = _CANONICAL_START_HOUR[label]
        d = date.today()
        start = datetime.combine(d, time(hour=start_h))
        if start <= now:
            raise HTTPException(status_code=422, detail="今天该时段已过，请选择明天或其他时段")
        return label, d.isoformat()

    hour = _legacy_start_hour(raw_slot)
    if hour is None:
        raise HTTPException(status_code=422, detail="预约时段请选 09:00–12:00、14:00–17:00 或 18:00–20:00")
    d = _legacy_day_offset(raw_slot, now.date()) or now.date()
    start = datetime.combine(d, time(hour=hour))
    if start <= now:
        raise HTTPException(status_code=422, detail="该时段已过，请选择其他时间")
    return raw_slot, d.isoformat()
