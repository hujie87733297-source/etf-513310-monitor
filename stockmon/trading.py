"""A 股交易时段判断（北京时间，周一到周五）。

标准交易时段：
    上午 09:30 - 11:30
    下午 13:00 - 15:00
仅用于「是否检测新信号」的守门；进行中的提醒序列不受此时段限制，会持续发完。
"""
from __future__ import annotations

from datetime import time

MORNING_START = time(9, 30)
MORNING_END = time(11, 30)
AFTERNOON_START = time(13, 0)
AFTERNOON_END = time(15, 0)


def is_trading_time(now) -> bool:
    """now 应为北京时间（带时区或 naive 均可）。"""
    if now.weekday() >= 5:  # 5=周六, 6=周日
        return False
    t = now.time()
    return (MORNING_START <= t <= MORNING_END) or (AFTERNOON_START <= t <= AFTERNOON_END)
