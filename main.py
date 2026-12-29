#!/usr/bin/env python3
"""中韩半导体ETF(513310) 5分钟 KDJ 低位抬升金叉监控。

用法：
    python main.py                正常执行（受外部定时器每分钟触发，仅交易时段检测）
    python main.py --test-mail    发送一封测试邮件（手动开关，验证提醒通道）
    python main.py --dry-run      演练：不发邮件、不写状态
    python main.py --reset        重置提醒序列状态（测试中用于重新触发）
"""
from __future__ import annotations

import argparse
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

from stockmon.clock import CN_TZ
from stockmon.config import MonitorConfig, load_state, save_state
from stockmon.envutil import env_bool
from stockmon.kdj import calculate_kdj, detect_signal
from stockmon.kline import fetch_kline, is_kline_fresh
from stockmon.notifier import MailConfig, render_error, render_signal, render_test, send_mail
from stockmon.sequence import SequenceManager
from stockmon.trading import is_trading_time

ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="513310 5分钟KDJ监控")
    parser.add_argument("--config", type=Path, default=ROOT / "config" / "config.json")
    parser.add_argument("--state", type=Path, default=ROOT / "config" / "state.json")
    parser.add_argument("--dry-run", action="store_true", help="不发邮件、不写状态")
    parser.add_argument("--reset", action="store_true", help="重置提醒状态")
    parser.add_argument("--test-mail", action="store_true", help="发送一封测试邮件")
    args = parser.parse_args()

    now = datetime.now(CN_TZ)
    try:
        cfg = MonitorConfig.load(args.config)
        state = load_state(args.state)

        # 手动测试开关：命令行 --test-mail 或环境变量 SEND_TEST_EMAIL=true
        if args.test_mail or env_bool("SEND_TEST_EMAIL", False):
            mail = MailConfig.from_env()
            send_mail(mail, "【测试邮件】513310 KDJ监控提醒通道正常",
                      render_test(now, symbol=cfg.symbol, name=cfg.name),
                      dry_run=args.dry_run)
            print("测试邮件已发送")
            return 0
        if args.reset:
            state = {"version": 1, "sequence": None, "done": {}, "meta": {}}
            if not args.dry_run:
                save_state(args.state, state)
            print("状态已重置")
            return 0

        manager = SequenceManager(
            state, alert_count=cfg.alert_count, interval_seconds=cfg.alert_interval_seconds
        )
        seq = state.get("sequence")
        print(f"[{now:%Y-%m-%d %H:%M:%S}] 运行 · 当前序列={'进行中' if seq else '无'}")

        signal = None
        # 有进行中的序列时，只推进序列（不受交易时段限制，保证10条发完），不重复检测新信号
        if seq is None:
            # 只在 A 股交易时段检测新信号，避免非开盘时间频繁检查浪费资源
            if not is_trading_time(now):
                print(f"[{now:%H:%M}] 非交易时段，跳过检查")
                return 0
            bars = fetch_kline(cfg.symbol, scale=cfg.scale, limit=cfg.kline_limit)
            if not is_kline_fresh(bars, now=now, max_age_hours=cfg.max_quote_age_hours):
                print("K线已过期（可能休市），跳过")
                return 0
            points = calculate_kdj(bars, period=cfg.period)
            signal = detect_signal(points, cfg=cfg)
            state["meta"]["last_bar"] = bars[-1].time.isoformat()
            if signal:
                print(f"[命中] {signal.label} K={signal.k:.2f} D={signal.d:.2f} "
                      f"J={signal.j:.2f} (起涨低点 {signal.j_low:.2f})")
            else:
                p = points[-1]
                print(f"[未命中] K={p.k:.2f} D={p.d:.2f} J={p.j:.2f} 收{p.close:.3f}")

        sig, seq_no, seq_total, action = manager.step(now=now, signal=signal)
        print(f"[序列] 动作={action} 第{seq_no}/{seq_total}条")

        # 仅在状态真正变化（发信/序列结束）时才写文件，避免每分钟都提交
        if action in {"send", "start", "finish"}:
            if sig is not None:
                mail = MailConfig.from_env()
                subject = f"【{sig.label}】{cfg.name} 513310 · 第{seq_no}/{seq_total}条 {now:%H:%M}"
                send_mail(mail, subject, render_signal(sig, seq_no=seq_no, seq_total=seq_total, now=now),
                          dry_run=args.dry_run)
            if not args.dry_run:
                save_state(args.state, state)
                print("状态已保存")
        return 0

    except Exception as exc:  # noqa: BLE001
        print(f"[错误] {exc}", file=sys.stderr)
        traceback.print_exc()
        try:
            mail = MailConfig.from_env()
            send_mail(mail, "【监控异常】513310 KDJ任务失败", render_error(str(exc), now=now),
                      dry_run=args.dry_run)
        except Exception as mail_exc:  # noqa: BLE001
            print(f"[错误] 异常通知发送失败: {mail_exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
