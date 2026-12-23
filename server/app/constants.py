"""业务常量：手机号、预约时段白名单与系统内置混装暂存品类名。"""
import re

PHONE_RE = re.compile(r"^1\d{10}$")
PHONE_SEARCH_RE = re.compile(r"1\d{10}")

# 固定上门时段档：(标签, 起始小时)
SLOT_DEFS: tuple[tuple[str, int], ...] = (
    ("09:00–12:00", 9),
    ("14:00–17:00", 14),
    ("18:00–20:00", 18),
)
ALLOWED_SLOTS = {label for label, _ in SLOT_DEFS}

# 兼容老客户端自由文案时段里的时间档片段（如「明天上午 9:00–12:00」「今天下午 14:00–17:00」）
LEGACY_SLOT_PATTERN = re.compile(r"(?:09:00|9:00|14:00|18:00)\s*[-–]\s*(?:12:00|17:00|20:00)")

MIXED_STAGING_NAME = "混装暂存"
MIXED_STAGING_GROUP = "其他"
