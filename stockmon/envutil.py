"""环境变量读取工具。

GitHub Actions 里未设置的 Secrets 会传入空字符串 ""，而不是让变量不存在。
直接用 os.environ.get(name, default) 拿到的是 ""，再做 int("") / 布尔判断就会出错。
本模块统一处理空字符串，回退到默认值。
"""
from __future__ import annotations

import os

_TRUE = {"1", "true", "yes", "on", "y", "t"}
_FALSE = {"0", "false", "no", "off", "n", "f"}


def env_str(name: str, default: str = "") -> str:
    """读取字符串；空字符串视为未设置，返回默认值。"""
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    return value.strip()


def env_bool(name: str, default: bool = False) -> bool:
    """读取布尔值；空字符串或无法识别的值都回退到默认值，绝不抛异常。"""
    value = os.environ.get(name)
    if value is None or not value.strip():
        return default
    normalized = value.strip().lower()
    if normalized in _TRUE:
        return True
    if normalized in _FALSE:
        return False
    return default


def env_int(name: str, default: int) -> int:
    """读取整数；空字符串或非法值回退到默认值，绝不抛异常。"""
    value = env_str(name)
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default
