"""5分钟KDJ「J低位抬升金叉」信号测试。"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from stockmon.config import MonitorConfig  # noqa: E402
from stockmon.kdj import KDJPoint, calculate_kdj, detect_signal  # noqa: E402
from stockmon.kline import Bar  # noqa: E402

BASE = datetime(2026, 12, 28, 9, 35)


def make_points(j_seq: list[float], k_seq: list[float] | None = None,
                d_seq: list[float] | None = None) -> list[KDJPoint]:
    # 前面补 30 根中性点满足热身要求，信号形态放在末端
    pad = 30
    j_seq = [40.0] * pad + list(j_seq)
    if k_seq is not None:
        k_seq = [40.0] * pad + list(k_seq)
    if d_seq is not None:
        d_seq = [40.0] * pad + list(d_seq)
    pts = []
    for i, j in enumerate(j_seq):
        k = k_seq[i] if k_seq else 40.0
        d = d_seq[i] if d_seq else 40.0
        pts.append(KDJPoint(BASE + timedelta(minutes=5 * i), k, d, j, 3.4))
    return pts


class KDJCalcTests(unittest.TestCase):
    def test_flat_gives_stable_50(self):
        bars = [Bar(BASE + timedelta(minutes=5 * i), 3.4, 3.41, 3.39, 3.4, 100)
                for i in range(40)]
        pts = calculate_kdj(bars)
        self.assertEqual(len(pts), 40)
        for p in pts:
            self.assertAlmostEqual(p.j, 50.0, places=3)

    def test_bounds_on_random(self):
        import random
        random.seed(7)
        price = 3.4
        bars = []
        for i in range(60):
            price = max(0.1, price * (1 + random.uniform(-0.01, 0.01)))
            bars.append(Bar(BASE + timedelta(minutes=5 * i), price, price * 1.004,
                            price * 0.996, price, 100))
        pts = calculate_kdj(bars)
        for p in pts:
            self.assertGreaterEqual(p.k, 0)
            self.assertLessEqual(p.k, 100)
            self.assertGreaterEqual(p.d, 0)
            self.assertLessEqual(p.d, 100)


class SignalFilterTests(unittest.TestCase):
    def setUp(self):
        self.cfg = MonitorConfig()

    def test_golden_cross_from_j_low_8_passes(self):
        # J 从 2 慢慢升到 20；K 从下方上穿 D
        j = [2, 3, 5, 8, 12, 16, 20]
        k = [20, 21, 22, 24, 26, 28, 32]
        d = [25, 25, 25, 25, 25, 29, 30]  # 前一根 K28<D29，本根 K32>D30 上穿
        sig = detect_signal(make_points(j, k, d), cfg=self.cfg)
        self.assertIsNotNone(sig)
        self.assertEqual(sig.kind, "golden_cross")
        self.assertLess(sig.j_low, 8)
        self.assertLess(sig.j, 50)

    def test_high_position_cross_rejected(self):
        # 交叉时 J 已经很高（65），虽曾经<8但属于高位二次交叉 -> 排除
        j = [2, 5, 20, 40, 55, 62, 68]
        k = [40, 45, 50, 55, 60, 65, 70]
        d = [45, 48, 52, 56, 62, 64, 67]
        sig = detect_signal(make_points(j, k, d), cfg=self.cfg)
        self.assertIsNone(sig)

    def test_no_j_below_8_rejected(self):
        # J 从未低于 8（起点 20）-> 排除
        j = [20, 22, 25, 28, 32, 36, 40]
        k = [20, 22, 24, 26, 28, 32, 36]
        d = [25, 26, 27, 28, 29, 30, 33]
        sig = detect_signal(make_points(j, k, d), cfg=self.cfg)
        self.assertIsNone(sig)

    def test_single_bar_spike_rejected(self):
        # J 低点紧挨着当前一根（未"慢慢"升高）-> 排除
        j = [30, 30, 30, 30, 30, 3, 20]
        k = [20, 20, 20, 20, 20, 20, 30]
        d = [25, 25, 25, 25, 25, 25, 26]
        sig = detect_signal(make_points(j, k, d), cfg=self.cfg)
        self.assertIsNone(sig)

    def test_near_golden_from_j_low_passes(self):
        # K 仍在 D 下方但差距收窄，J 从 4 慢慢抬升
        j = [4, 6, 9, 12, 15, 18]
        k = [18, 20, 22, 24, 26, 28]
        d = [32, 32, 32, 31, 30, 29.5]  # gap 从14收窄到1.5
        sig = detect_signal(make_points(j, k, d), cfg=self.cfg)
        self.assertIsNotNone(sig)
        self.assertEqual(sig.kind, "near_golden")

    def test_falling_j_rejected(self):
        # J 从低位短暂抬升后又下降 -> 不满足最近几根递增
        j = [2, 4, 8, 12, 10, 7]
        k = [20, 21, 22, 23, 24, 25]
        d = [26, 26, 26, 26, 26, 26]
        sig = detect_signal(make_points(j, k, d), cfg=self.cfg)
        self.assertIsNone(sig)


if __name__ == "__main__":
    unittest.main(verbosity=2)
