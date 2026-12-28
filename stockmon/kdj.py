"""5分钟 KDJ 计算与「J 低位抬升金叉」信号识别。

计算口径（行业通行 KDJ(9,3,3)）：
    RSV = (收盘价 - 最近N根最低价) / (最近N根最高价 - 最近N根最低价) * 100
    K   = 2/3 * 前K + 1/3 * RSV        （初值 50）
    D   = 2/3 * 前D + 1/3 * K          （初值 50）
    J   = 3*K - 2*D

信号（只做客观形态识别，不构成投资建议）：
    golden_cross  正在形成金叉：K 由下向上穿越 D
    near_golden   即将形成金叉：K 仍在 D 下方但差距很小且收窄、K 上行

核心过滤条件（用户要求）——三条同时满足才认：
    1. J 起涨点低：最近 j_rise_window 根内 J 曾 < j_low_threshold(8)
    2. J 慢慢升高：从低点到当前 J 总体上行，最近 min_rise_bars 根递增，
       且抬升至少经过 min_rise_bars 根（排除单根突刺）
    3. 排除高位交叉：交叉发生时 J 仍 <= j_high_cap，即是从低位抬升上来的交叉，
       而非 J 早已在高位（如 60/80）时的二次交叉假信号
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .kline import Bar
from .config import MonitorConfig


@dataclass(frozen=True)
class KDJPoint:
    time: datetime
    k: float
    d: float
    j: float
    close: float


@dataclass(frozen=True)
class Signal:
    kind: str             # golden_cross / near_golden
    label: str
    symbol: str
    name: str
    time: datetime        # 信号所在K线时间
    k: float
    d: float
    j: float
    j_low: float          # 起涨低点 J 值
    j_low_time: datetime  # 起涨低点时间
    price: float
    detail: str

    @property
    def key(self) -> str:
        # 用信号K线时间 + 类型做唯一键，避免同一交叉被重复启动提醒序列
        return f"{self.time:%Y-%m-%d %H:%M:%S}:{self.kind}"


def calculate_kdj(bars: list[Bar], period: int = 9) -> list[KDJPoint]:
    """按 (period,3,3) 递推计算 KDJ，返回与 bars 等长的序列。"""
    if period < 2:
        raise ValueError("period 必须 >= 2")
    if len(bars) < period:
        return []
    k_prev, d_prev = 50.0, 50.0
    points: list[KDJPoint] = []
    for i, bar in enumerate(bars):
        window = bars[max(0, i - period + 1): i + 1]
        lowest = min(b.low for b in window)
        highest = max(b.high for b in window)
        denom = highest - lowest
        rsv = 50.0 if denom == 0 else (bar.close - lowest) / denom * 100.0
        k = (2.0 / 3.0) * k_prev + (1.0 / 3.0) * rsv
        d = (2.0 / 3.0) * d_prev + (1.0 / 3.0) * k
        j = 3.0 * k - 2.0 * d
        points.append(KDJPoint(time=bar.time, k=k, d=d, j=j, close=bar.close))
        k_prev, d_prev = k, d
    return points


def _find_j_lift(
    points: list[KDJPoint],
    idx: int,
    *,
    j_low_threshold: float,
    rise_window: int,
    min_rise_bars: int,
    j_high_cap: float,
) -> tuple[float, datetime] | None:
    """检查 idx 这根是否满足「J 从 <j_low_threshold 慢慢升高、且仍在低位」的过滤。

    返回 (起涨低点J值, 起涨低点时间)；不满足返回 None。
    """
    cur = points[idx]
    # 条件3：排除高位交叉——J 已经冲到高位时的交叉不要
    if cur.j > j_high_cap:
        return None

    # 条件1：在最近 rise_window 根内寻找 J < 阈值的最低点
    start = max(0, idx - rise_window + 1)
    seg = points[start: idx + 1]
    low_pos = min(range(len(seg)), key=lambda p: seg[p].j)
    low = seg[low_pos]
    if low.j >= j_low_threshold:
        return None
    bars_since_low = idx - (start + low_pos)
    # 条件2：从低点到当前至少经过 min_rise_bars 根（"慢慢"升高，非单根突刺）
    if bars_since_low < min_rise_bars:
        return None
    if cur.j <= low.j + 1.0:
        return None

    # 抬升过程：低点之后 J 大体上行，最近 min_rise_bars 根严格递增
    after = seg[low_pos + 1:]
    for a, b in zip(after[-min_rise_bars:], after[-min_rise_bars + 1:]):
        if b.j <= a.j:
            return None
    # 整体上行：低点之后 J 的终点明显高于起点，且不允许深回撤
    if cur.j < low.j + 3.0:
        return None
    rising_count = sum(1 for a, b in zip(after, after[1:]) if b.j > a.j)
    if rising_count < max(1, len(after) * 0.6):
        return None

    return low.j, low.time


def detect_signal(
    points: list[KDJPoint],
    *,
    cfg: MonitorConfig,
    warmup_bars: int = 30,
    min_rise_bars: int = 2,
    j_high_cap: float = 50.0,
    cross_eps: float = 0.15,
) -> Signal | None:
    """检测最新一根 K 线上是否形成信号（金叉/即将金叉），并套用 J 低位抬升过滤。"""
    if len(points) < max(warmup_bars, cfg.period + cfg.j_rise_window):
        return None
    idx = len(points) - 1
    cur = points[idx]
    prev = points[idx - 1]

    lift = _find_j_lift(
        points, idx,
        j_low_threshold=cfg.j_low_threshold,
        rise_window=cfg.j_rise_window,
        min_rise_bars=min_rise_bars,
        j_high_cap=j_high_cap,
    )
    if lift is None:
        return None
    j_low, j_low_time = lift

    # 正在形成金叉：K 由下方上穿 D（带容差，处理钝化时 K/D 几乎相等）
    if prev.k <= prev.d + cross_eps and cur.k > cur.d + cross_eps:
        return Signal(
            kind="golden_cross", label="正在形成金叉", symbol=cfg.symbol, name=cfg.name,
            time=cur.time, k=cur.k, d=cur.d, j=cur.j, j_low=j_low, j_low_time=j_low_time,
            price=cur.close,
            detail=f"K 上穿 D；J 从 {j_low:.1f} 低位逐步抬升至 {cur.j:.1f}",
        )

    # 即将形成金叉：K 仍在 D 下方但差距小且收窄、K 上行
    if cur.k < cur.d and prev.k < prev.d:
        gap = cur.d - cur.k
        gap_prev = prev.d - prev.k
        if gap <= cfg.near_gap and gap < gap_prev and cur.k > prev.k:
            return Signal(
                kind="near_golden", label="即将形成金叉", symbol=cfg.symbol, name=cfg.name,
                time=cur.time, k=cur.k, d=cur.d, j=cur.j, j_low=j_low, j_low_time=j_low_time,
                price=cur.close,
                detail=f"K 距 D 仅 {gap:.2f} 且收窄；J 从 {j_low:.1f} 低位逐步抬升至 {cur.j:.1f}",
            )

    return None
