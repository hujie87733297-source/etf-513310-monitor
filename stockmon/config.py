"""配置加载（零第三方依赖）。"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


@dataclass(frozen=True)
class MonitorConfig:
    symbol: str = "sh513310"
    name: str = "中韩半导体ETF"
    scale: int = 5                      # K线周期（分钟）
    period: int = 9                     # KDJ 的 N 参数
    kline_limit: int = 120              # 抓取K线根数
    j_low_threshold: float = 8.0        # J 必须从此值下方起涨
    j_rise_window: int = 10             # 追溯 J 低位抬升的窗口（根）
    near_gap: float = 2.0               # 即将金叉：K 距 D 的差距阈值
    alert_count: int = 10               # 连续提醒条数
    alert_interval_seconds: int = 60    # 每条提醒间隔（秒）
    max_quote_age_hours: float = 12     # 行情新鲜度上限

    @classmethod
    def load(cls, path: Path) -> "MonitorConfig":
        with path.open(encoding="utf-8") as fh:
            raw: dict[str, Any] = json.load(fh)
        cfg = cls(
            symbol=str(raw.get("symbol", "sh513310")).strip().lower(),
            name=str(raw.get("name", "中韩半导体ETF")),
            scale=int(raw.get("scale", 5)),
            period=int(raw.get("period", 9)),
            kline_limit=int(raw.get("kline_limit", 120)),
            j_low_threshold=float(raw.get("j_low_threshold", 8.0)),
            j_rise_window=int(raw.get("j_rise_window", 10)),
            near_gap=float(raw.get("near_gap", 2.0)),
            alert_count=int(raw.get("alert_count", 10)),
            alert_interval_seconds=int(raw.get("alert_interval_seconds", 60)),
            max_quote_age_hours=float(raw.get("max_quote_age_hours", 12)),
        )
        cfg.validate()
        return cfg

    def validate(self) -> None:
        if not self.symbol.startswith(("sh", "sz", "bj")):
            raise ValueError("symbol 需以 sh/sz/bj 开头，如 sh513310")
        if self.scale <= 0:
            raise ValueError("scale 必须为正整数")
        if self.period < 2:
            raise ValueError("period 必须 >= 2")
        if self.alert_count < 1:
            raise ValueError("alert_count 必须 >= 1")
        if self.alert_interval_seconds < 1:
            raise ValueError("alert_interval_seconds 必须 >= 1")


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": 1, "sequence": None, "done": {}, "meta": {}}
    try:
        text = path.read_text(encoding="utf-8")
        if "<<<<<<<" in text or ">>>>>>>" in text:
            return {"version": 1, "sequence": None, "done": {}, "meta": {}}
        state = json.loads(text)
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return {"version": 1, "sequence": None, "done": {}, "meta": {}}
    for key, default in (("sequence", None), ("done", {}), ("meta", {})):
        if key not in state:
            state[key] = default
    return state


def save_state(path: Path, state: dict[str, Any]) -> None:
    """原子写入。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".state-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        if Path(tmp).exists():
            Path(tmp).unlink()
