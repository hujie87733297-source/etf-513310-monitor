"""交易时段判断与测试邮件开关测试。"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from stockmon.trading import is_trading_time  # noqa: E402


def cn(year=2026, month=12, day=28, hour=10, minute=0):  # 2026-12-28 是周一
    return datetime(year, month, day, hour, minute)


class TradingTimeTests(unittest.TestCase):
    def test_morning_session(self):
        self.assertTrue(is_trading_time(cn(hour=9, minute=30)))
        self.assertTrue(is_trading_time(cn(hour=10, minute=0)))
        self.assertTrue(is_trading_time(cn(hour=11, minute=30)))

    def test_afternoon_session(self):
        self.assertTrue(is_trading_time(cn(hour=13, minute=0)))
        self.assertTrue(is_trading_time(cn(hour=14, minute=30)))
        self.assertTrue(is_trading_time(cn(hour=15, minute=0)))

    def test_before_open_and_lunch_break(self):
        self.assertFalse(is_trading_time(cn(hour=9, minute=29)))
        self.assertFalse(is_trading_time(cn(hour=11, minute=31)))
        self.assertFalse(is_trading_time(cn(hour=12, minute=30)))
        self.assertFalse(is_trading_time(cn(hour=15, minute=1)))

    def test_after_close_and_night(self):
        self.assertFalse(is_trading_time(cn(hour=16, minute=0)))
        self.assertFalse(is_trading_time(cn(hour=20, minute=0)))
        self.assertFalse(is_trading_time(cn(hour=2, minute=0)))

    def test_weekends_closed(self):
        # 2026-12-26 周六, 2026-12-27 周日
        self.assertFalse(is_trading_time(cn(day=26, hour=10, minute=0)))
        self.assertFalse(is_trading_time(cn(day=27, hour=14, minute=0)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
