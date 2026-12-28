"""分钟 K 线抓取：新浪财经公开接口，支持 5/15/30/60 分钟周期。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from . import http

SINA_KLINE_URL = (
    "https://quotes.sina.cn/cn/api/json_v2.php/"
    "CN_MarketDataService.getKLineData?symbol={symbol}&scale={scale}&ma=no&datalen={limit}"
)
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


@dataclass(frozen=True)
class Bar:
    time: datetime          # naive，交易所本地时间（北京时间）
    open: float
    high: float
    low: float
    close: float
    volume: float


def fetch_kline(symbol: str, *, scale: int = 5, limit: int = 120, timeout: float = 12.0) -> list[Bar]:
    """抓取分钟 K 线，返回时间升序列表。"""
    url = SINA_KLINE_URL.format(symbol=symbol, scale=scale, limit=limit)
    raw = http.get(url, headers={"User-Agent": UA}, timeout=timeout).decode("utf-8", errors="replace")
    try:
        rows = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{symbol} K线返回非JSON: {raw[:120]}") from exc
    if not isinstance(rows, list) or not rows:
        raise RuntimeError(f"{symbol} K线返回空数据")

    bars: list[Bar] = []
    for row in rows:
        try:
            bar = Bar(
                time=datetime.strptime(row["day"], "%Y-%m-%d %H:%M:%S"),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row.get("volume", 0)),
            )
        except (KeyError, ValueError, TypeError):
            continue
        if bar.high <= 0 or bar.low <= 0 or bar.close <= 0:
            continue
        bars.append(bar)

    if len(bars) < 20:
        raise RuntimeError(f"{symbol} 有效K线不足（{len(bars)} 根）")

    bars.sort(key=lambda b: b.time)
    return bars


def is_kline_fresh(bars: list[Bar], *, now: datetime, max_age_hours: float) -> bool:
    """判断最新一根K线是否新鲜，避免周末/休市用陈旧数据误报。"""
    if not bars:
        return False
    now_local = now.replace(tzinfo=None) if now.tzinfo else now
    age = now_local - bars[-1].time
    return timedelta(minutes=-5) <= age <= timedelta(hours=max_age_hours)
