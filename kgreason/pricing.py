"""DeepSeek 的价格表和高峰时段判定。

价格来自官方文档"模型 & 价格"页（中文），2026-12-20 读取，单位：人民币元 / 百万 token。
deepseek-flash（页面标注为 DeepSeek-V4.1-Flash-1214）：
    输入-缓存命中 0.02（空闲）/ 0.04（高峰）
    输入-缓存未命中 1（空闲）/ 2（高峰）
    输出 4（空闲）/ 8（高峰）
高峰时段：北京时间周一至周五（不含中国法定节假日）9:00-12:00、14:00-18:00；
其余时段（包括周末和中国法定节假日全天）为空闲时段。
写论文前要按官方页面再核对一次这些数字。
"""
from __future__ import annotations

from datetime import date, datetime

from .config import BJT

PRICE_PER_M_TOKENS: dict[str, dict[str, dict[str, float]]] = {
    "deepseek-flash": {
        "peak": {"cache_hit": 0.04, "cache_miss": 2.0, "output": 8.0},
        "off_peak": {"cache_hit": 0.02, "cache_miss": 1.0, "output": 4.0},
    },
}

# 实验期间（2026-12 到 2027-01）会遇到的法定节假日。调休换来的休息日不是法定节假日，
# 按官方定义不算节假日。预算护栏一律按高峰价算，所以这个列表只影响"按时段计"的参考值。
STATUTORY_HOLIDAYS: set[date] = {date(2027, 1, 1)}


def is_peak(dt: datetime) -> bool:
    d = dt.astimezone(BJT)
    if d.weekday() >= 5 or d.date() in STATUTORY_HOLIDAYS:
        return False
    minutes = d.hour * 60 + d.minute
    return 9 * 60 <= minutes < 12 * 60 or 14 * 60 <= minutes < 18 * 60


def cached_tokens(usage: dict) -> int:
    """响应 usage 里的缓存命中 token 数。DeepSeek 用 prompt_cache_hit_tokens，
    OpenAI 兼容写法是 prompt_tokens_details.cached_tokens，两种都认。"""
    v = usage.get("prompt_cache_hit_tokens")
    if v is None:
        v = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
    return int(v or 0)


def cost_cny(usage: dict, model: str, peak: bool) -> float:
    p = PRICE_PER_M_TOKENS[model]["peak" if peak else "off_peak"]
    hit = cached_tokens(usage)
    miss = max(int(usage.get("prompt_tokens", 0)) - hit, 0)
    out = int(usage.get("completion_tokens", 0))
    return (hit * p["cache_hit"] + miss * p["cache_miss"] + out * p["output"]) / 1e6
