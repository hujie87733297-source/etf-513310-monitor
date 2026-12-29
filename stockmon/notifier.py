"""邮件发送：SMTP 与 Resend 双通道，正文为兼容主流邮箱的 HTML。"""
from __future__ import annotations

import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from html import escape

from . import http
from .envutil import env_bool, env_int, env_str
from .kdj import Signal

RESEND_URL = "https://api.resend.com/emails"


@dataclass
class MailConfig:
    provider: str
    to: list[str]
    sender: str

    @classmethod
    def from_env(cls) -> "MailConfig":
        provider = env_str("MAIL_PROVIDER", "smtp").lower()
        to = [x.strip() for x in env_str("MAIL_TO").split(",") if x.strip()]
        sender = env_str("MAIL_FROM")
        if not to:
            raise ValueError("缺少环境变量 MAIL_TO")
        if not sender:
            raise ValueError("缺少环境变量 MAIL_FROM")
        if provider not in {"smtp", "resend"}:
            raise ValueError("MAIL_PROVIDER 只能是 smtp 或 resend")
        return cls(provider=provider, to=to, sender=sender)


def send_mail(mail: MailConfig, subject: str, html: str, *, dry_run: bool = False) -> None:
    if dry_run:
        print(f"[演练] 邮件主题: {subject}")
        print(f"[演练] 收件人: {', '.join(mail.to)}")
        return
    if mail.provider == "smtp":
        _send_smtp(mail, subject, html)
    else:
        _send_resend(mail, subject, html)


def _send_smtp(mail: MailConfig, subject: str, html: str) -> None:
    host = env_str("SMTP_HOST", "smtp.qq.com")
    port = env_int("SMTP_PORT", 465)
    user = env_str("SMTP_USER")
    password = env_str("SMTP_PASSWORD")
    use_ssl = env_bool("SMTP_USE_SSL", True)
    if not user or not password:
        raise ValueError("SMTP 方式需要 SMTP_USER 和 SMTP_PASSWORD（授权码）")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = mail.sender
    msg["To"] = ", ".join(mail.to)
    msg.set_content("本邮件为 HTML 格式，请使用支持 HTML 的邮件客户端查看。")
    msg.add_alternative(html, subtype="html")

    context = ssl.create_default_context()
    if use_ssl:
        with smtplib.SMTP_SSL(host, port, context=context, timeout=20) as server:
            server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls(context=context)
            server.login(user, password)
            server.send_message(msg)


def _send_resend(mail: MailConfig, subject: str, html: str) -> None:
    api_key = env_str("RESEND_API_KEY")
    if not api_key:
        raise ValueError("Resend 方式需要 RESEND_API_KEY")
    status, body = http.post_json(
        RESEND_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        payload={"from": mail.sender, "to": mail.to, "subject": subject, "html": html},
        timeout=20,
    )
    if not 200 <= status < 300:
        raise RuntimeError(f"Resend 发送失败 HTTP {status}: {body[:300]}")


def render_signal(sig: Signal, *, seq_no: int, seq_total: int, now: datetime) -> str:
    """渲染单条信号提醒（带第几条/共几条）。"""
    return _wrap(
        f"<h2 style='font-size:17px;margin:0 0 4px;color:#c0392b'>"
        f"{escape(sig.label)} · 第 {seq_no}/{seq_total} 条</h2>"
        f"<p style='color:#888;font-size:13px;margin:0 0 18px'>"
        f"{escape(sig.name)}（{sig.symbol.upper()}）· 5分钟 KDJ(9,3,3) · "
        f"发送时间 {now:%Y-%m-%d %H:%M:%S}（北京时间）</p>"
        "<table style='width:100%;border-collapse:collapse;font-size:14px'>"
        "<tr><td style='padding:8px 12px;border-bottom:1px solid #eee;color:#666'>当前价</td>"
        f"<td style='padding:8px 12px;border-bottom:1px solid #eee'>{sig.price:.3f}</td></tr>"
        "<tr><td style='padding:8px 12px;border-bottom:1px solid #eee;color:#666'>信号K线时间</td>"
        f"<td style='padding:8px 12px;border-bottom:1px solid #eee'>{sig.time:%m-%d %H:%M}</td></tr>"
        "<tr><td style='padding:8px 12px;border-bottom:1px solid #eee;color:#666'>K / D / J</td>"
        f"<td style='padding:8px 12px;border-bottom:1px solid #eee'>"
        f"{sig.k:.2f} / {sig.d:.2f} / {sig.j:.2f}</td></tr>"
        "<tr><td style='padding:8px 12px;border-bottom:1px solid #eee;color:#666'>J 起涨低点</td>"
        f"<td style='padding:8px 12px;border-bottom:1px solid #eee'>"
        f"{sig.j_low:.2f}（{sig.j_low_time:%m-%d %H:%M}）</td></tr>"
        "<tr><td style='padding:8px 12px;border-bottom:1px solid #eee;color:#666'>判定说明</td>"
        f"<td style='padding:8px 12px;border-bottom:1px solid #eee'>{escape(sig.detail)}</td></tr>"
        "</table>"
        f"<p style='color:#999;font-size:12px;margin:16px 0 0'>"
        f"本次条件触发后将连续发送 {seq_total} 条提醒（每条间隔约 1 分钟），此为第 {seq_no} 条。</p>"
    )


def render_test(now: datetime, *, symbol: str = "sh513310", name: str = "中韩半导体ETF") -> str:
    """手动触发的测试邮件，用于确认提醒通道正常。"""
    return _wrap(
        "<h2 style='font-size:17px;margin:0 0 4px;color:#1e8449'>测试邮件 · 提醒通道正常</h2>"
        f"<p style='color:#888;font-size:13px;margin:0 0 18px'>发送时间 {now:%Y-%m-%d %H:%M:%S}（北京时间）</p>"
        "<p style='font-size:14px;margin:0 0 12px'>这是一封手动触发的测试邮件，说明邮件发送配置正确。</p>"
        "<table style='width:100%;border-collapse:collapse;font-size:14px'>"
        "<tr><td style='padding:8px 12px;border-bottom:1px solid #eee;color:#666'>监控标的</td>"
        f"<td style='padding:8px 12px;border-bottom:1px solid #eee'>{escape(name)}（{symbol.upper()}）</td></tr>"
        "<tr><td style='padding:8px 12px;border-bottom:1px solid #eee;color:#666'>监控周期</td>"
        "<td style='padding:8px 12px;border-bottom:1px solid #eee'>5 分钟 KDJ(9,3,3)</td></tr>"
        "<tr><td style='padding:8px 12px;border-bottom:1px solid #eee;color:#666'>运行时间</td>"
        "<td style='padding:8px 12px;border-bottom:1px solid #eee'>工作日 9:30-11:30、13:00-15:00</td></tr>"
        "</table>"
        "<p style='color:#888;font-size:12px;margin:16px 0 0'>"
        "开盘后若出现符合条件的信号，将自动连发 10 条提醒（每条间隔约 1 分钟）。</p>"
    )


def render_error(message: str, *, now: datetime) -> str:
    return _wrap(
        "<h2 style='font-size:17px;margin:0 0 12px;color:#c0392b'>监控异常提醒</h2>"
        f"<p style='font-size:14px'>{escape(message)}</p>"
        f"<p style='color:#888;font-size:13px'>发生时间 {now:%Y-%m-%d %H:%M}（北京时间）</p>"
    )


def _wrap(body: str) -> str:
    return (
        "<div style='font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Arial,sans-serif;"
        "color:#222;line-height:1.6;max-width:680px'>"
        + body
        + "<hr style='border:0;border-top:1px solid #eee;margin:24px 0 12px'>"
        "<p style='color:#999;font-size:12px;margin:0'>"
        "本邮件由自动监控程序发出。行情来自公开接口，可能延迟或不准确，仅供参考，不构成投资建议。"
        "</p></div>"
    )
