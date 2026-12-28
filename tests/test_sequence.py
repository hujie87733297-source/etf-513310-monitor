"""连发10条、间隔1分钟的提醒序列状态机测试。"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from stockmon.kdj import Signal  # noqa: E402
from stockmon.sequence import SequenceManager  # noqa: E402

NOW = datetime(2026, 12, 28, 10, 0)
BAR = NOW - timedelta(minutes=5)


def make_signal() -> Signal:
    return Signal(
        kind="near_golden", label="即将形成金叉", symbol="sh513310", name="中韩半导体ETF",
        time=BAR, k=28, d=29.5, j=18, j_low=4, j_low_time=BAR - timedelta(minutes=30),
        price=3.42, detail="test",
    )


class SequenceTests(unittest.TestCase):
    def setUp(self):
        self.state = {"version": 1, "sequence": None, "done": {}, "meta": {}}
        self.mgr = SequenceManager(self.state, alert_count=10, interval_seconds=60)

    def test_sends_exactly_10_messages_1_minute_apart(self):
        sig = make_signal()
        sent = []
        # 模拟每分钟运行一次，共 15 分钟
        for minute in range(15):
            t = NOW + timedelta(minutes=minute)
            s, no, total, action = self.mgr.step(now=t, signal=sig if minute == 0 else None)
            if action in {"start", "send", "finish"} and s is not None:
                sent.append((minute, no))
        self.assertEqual(len(sent), 10)
        self.assertEqual([n for _, n in sent], list(range(1, 11)))
        self.assertEqual([m for m, _ in sent], list(range(10)))
        self.assertIsNone(self.state["sequence"])
        self.assertIn(sig.key, self.state["done"])

    def test_no_send_before_interval(self):
        sig = make_signal()
        s1, n1, _, a1 = self.mgr.step(now=NOW, signal=sig)
        self.assertEqual((a1, n1), ("start", 1))
        # 20秒后不应发送
        s2, _, _, a2 = self.mgr.step(now=NOW + timedelta(seconds=20), signal=None)
        self.assertEqual(a2, "wait")
        self.assertIsNone(s2)
        # 60秒后发送第2条
        s3, n3, _, a3 = self.mgr.step(now=NOW + timedelta(seconds=60), signal=None)
        self.assertEqual((a3, n3), ("send", 2))

    def test_same_signal_not_restarted_after_finish(self):
        sig = make_signal()
        for minute in range(10):
            self.mgr.step(now=NOW + timedelta(minutes=minute), signal=sig if minute == 0 else None)
        # 完成后再次检测到同一信号，不应重启
        s, _, _, action = self.mgr.step(now=NOW + timedelta(minutes=11), signal=sig)
        self.assertEqual(action, "none")
        self.assertIsNone(s)

    def test_new_signal_bar_can_start_new_sequence(self):
        sig = make_signal()
        for minute in range(10):
            self.mgr.step(now=NOW + timedelta(minutes=minute), signal=sig if minute == 0 else None)
        # 新K线时间的信号可以启动新序列
        new_sig = Signal(
            kind="golden_cross", label="正在形成金叉", symbol="sh513310", name="中韩半导体ETF",
            time=BAR + timedelta(minutes=5), k=31, d=30, j=24, j_low=4,
            j_low_time=BAR - timedelta(minutes=30), price=3.45, detail="test",
        )
        s, no, _, action = self.mgr.step(now=NOW + timedelta(minutes=11), signal=new_sig)
        self.assertEqual(action, "start")
        self.assertEqual(no, 1)

    def test_wait_does_not_detect_new_signal(self):
        sig = make_signal()
        self.mgr.step(now=NOW, signal=sig)
        new_sig = Signal(
            kind="golden_cross", label="正在形成金叉", symbol="sh513310", name="中韩半导体ETF",
            time=BAR + timedelta(minutes=5), k=31, d=30, j=24, j_low=4,
            j_low_time=BAR - timedelta(minutes=30), price=3.45, detail="test",
        )
        s, _, _, action = self.mgr.step(now=NOW + timedelta(seconds=20), signal=new_sig)
        self.assertEqual(action, "wait")


if __name__ == "__main__":
    unittest.main(verbosity=2)
