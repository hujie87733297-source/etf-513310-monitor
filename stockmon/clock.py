"""北京时间：中国不实行夏令时，固定 UTC+8 比时区数据库更可靠且零依赖。"""
from __future__ import annotations

from datetime import timedelta, timezone

CN_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")


def now_cn():
    from datetime import datetime
    return datetime.now(CN_TZ)
