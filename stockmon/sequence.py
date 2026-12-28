"""连发提醒序列状态机：触发一次 -> 连续发 alert_count 条，每条间隔 interval 秒。

调度约定：外部定时器（cron-job.org）每分钟触发一次本程序。
因此设计为「每次运行最多推进一条」：
    - 有进行中的序列：距上次发送达到间隔，就发下一条；发满后结束并记入 done
    - 无进行中序列：检测信号，命中且未处理过则启动序列并发第 1 条
这样无需在单次运行里 sleep 10 分钟，既省 GitHub 免费分钟数，也避免超时/并发。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .config import parse_iso
from .kdj import Signal


def _signal_to_dict(sig: Signal) -> dict:
    return {
        "kind": sig.kind,
        "label": sig.label,
        "symbol": sig.symbol,
        "name": sig.name,
        "time": sig.time.isoformat(),
        "k": sig.k,
        "d": sig.d,
        "j": sig.j,
        "j_low": sig.j_low,
        "j_low_time": sig.j_low_time.isoformat(),
        "price": sig.price,
        "detail": sig.detail,
        "key": sig.key,
    }


def signal_from_dict(d: dict) -> Signal:
    return Signal(
        kind=d["kind"], label=d["label"], symbol=d["symbol"], name=d["name"],
        time=datetime.fromisoformat(d["time"]), k=float(d["k"]), d=float(d["d"]),
        j=float(d["j"]), j_low=float(d["j_low"]),
        j_low_time=datetime.fromisoformat(d["j_low_time"]),
        price=float(d["price"]), detail=d["detail"],
    )


class SequenceManager:
    def __init__(self, state: dict, *, alert_count: int, interval_seconds: int):
        self.state = state
        self.count = alert_count
        self.interval = interval_seconds
        # 容忍定时器抖动：达到 interval-10 秒即视为到下一条时间，避免 57 秒被跳过
        self.tolerance = min(10, interval_seconds // 3)

    def step(self, *, now: datetime, signal: Signal | None) -> tuple[Signal | None, int, int, str]:
        """推进一步。返回 (要发送的信号, 第几条, 总数, 动作说明)。

        动作: "send" / "start" / "finish" / "wait" / "none"
        """
        seq = self.state.get("sequence")

        # 1) 有进行中的序列：按间隔推进
        if seq:
            last = parse_iso(seq.get("last_sent_at"))
            ready = last is None or (now - last) >= timedelta(seconds=self.interval - self.tolerance)
            if not ready:
                return None, seq["sent"], self.count, "wait"
            if seq["sent"] < self.count:
                seq["sent"] += 1
                seq["last_sent_at"] = now.isoformat()
                sig = signal_from_dict(seq["signal"])
                action = "send"
                if seq["sent"] >= self.count:
                    self.state["done"][seq["signal_key"]] = now.isoformat()
                    self.state["sequence"] = None
                    action = "finish"
                self._prune_done()
                return sig, seq["sent"], self.count, action
            # 兜底：已满但状态未清理
            self.state["done"][seq["signal_key"]] = now.isoformat()
            self.state["sequence"] = None
            return None, self.count, self.count, "finish"

        # 2) 无序列：检测新信号
        if signal is None:
            return None, 0, self.count, "none"
        if signal.key in self.state["done"]:
            return None, 0, self.count, "none"

        self.state["sequence"] = {
            "signal_key": signal.key,
            "signal": _signal_to_dict(signal),
            "sent": 1,
            "last_sent_at": now.isoformat(),
            "started_at": now.isoformat(),
        }
        if self.count <= 1:
            self.state["done"][signal.key] = now.isoformat()
            self.state["sequence"] = None
        return signal, 1, self.count, "start"

    def _prune_done(self, keep: int = 50) -> None:
        done = self.state["done"]
        if len(done) > keep:
            items = sorted(done.items(), key=lambda kv: kv[1], reverse=True)[:keep]
            self.state["done"] = dict(items)
