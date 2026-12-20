"""DeepSeek 在线 API 客户端（OpenAI 兼容格式）。

- 只访问 https://api.deepseek.com：主机白名单，并检查域名解析结果不是本机、内网或保留地址。
- 请求体固定 temperature=0，并带 thinking={"type": "disabled"} 关闭思考模式。
- 按请求内容做缓存，同样的请求第二次不再发送。
- 每次请求和响应原样追加到 results/api_archive/<run>.jsonl，不保存 Authorization 头。
- 预算护栏：真实调用按时段价累计（法定节假日按高峰价算，只会多估、不会少估），加上在途请求的最坏估计，
  到本人同意的预算上限就不再发送。历史花费从存档里重新汇总，存档是唯一的账本。
- 限流（429）和服务端错误按指数退避重试。
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import secrets
import socket
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from ..pricing import BJT, PRICE_PER_M_TOKENS, cost_cny, is_peak

ALLOWED_HOST = "api.deepseek.com"
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
ARCHIVE_ROTATE_BYTES = 40 * 1024 * 1024
TOKENS_PER_CHAR_UPPER = 1.5  # 估算一次请求最坏输入 token 数时用的上限


class LLMError(RuntimeError):
    """接口调用失败。"""


class BudgetExceeded(LLMError):
    """累计费用会达到预算上限，请求没有发出。"""


@dataclass
class LLMResult:
    content: str
    finish_reason: str | None
    usage: dict[str, Any]
    source: str               # "api" 或 "cache"
    cost_all_peak: float      # 这次响应全按高峰价折算的费用
    cost_by_time: float       # 这次响应按时段价折算的费用
    latency_s: float
    model_reported: str | None


def validate_base_url(url: str) -> str:
    """只接受 https://api.deepseek.com，并确认它解析到的是公网地址。返回规范化的基地址。"""
    parts = urlsplit(url.strip())
    if parts.scheme != "https":
        raise ValueError(f"LLM_BASE_URL 只允许 https，现在是 {parts.scheme}")
    if parts.hostname != ALLOWED_HOST:
        raise ValueError(f"LLM_BASE_URL 的主机只允许 {ALLOWED_HOST}")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("LLM_BASE_URL 不能带用户名、密码、查询串或片段")
    if parts.port not in (None, 443):
        raise ValueError("LLM_BASE_URL 只能用 443 端口")
    for info in socket.getaddrinfo(ALLOWED_HOST, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError(f"{ALLOWED_HOST} 解析到了非公网地址：{ip}")
    return f"https://{ALLOWED_HOST}"


def request_fingerprint(model: str, body: dict) -> str:
    """请求内容的指纹，用作缓存键。stream 这类不影响结果的字段不参与。"""
    core = {k: v for k, v in body.items() if k != "stream"}
    s = json.dumps(core, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def spent_so_far(archive_dir: Path) -> tuple[float, float, int]:
    """扫描已有存档，汇总真实调用的费用和调用次数：返回 (按时段价, 全按高峰价, 次数)。"""
    by_time, all_peak, n = 0.0, 0.0, 0
    archive_dir = Path(archive_dir)
    if not archive_dir.is_dir():
        return by_time, all_peak, n
    for p in sorted(archive_dir.glob("*.jsonl")):
        with p.open(encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("source") == "api" and rec.get("cost_cny"):
                    by_time += rec["cost_cny"]["by_time_of_day"]
                    all_peak += rec["cost_cny"]["all_peak"]
                    n += 1
    return by_time, all_peak, n


def list_models(cfg: dict[str, str], timeout_s: float = 30.0) -> dict[str, Any]:
    """调用列模型接口。它只返回模型元数据，不生成 token，不产生费用。返回值里不含 key。"""
    base = validate_base_url(cfg["LLM_BASE_URL"])
    key = cfg["LLM_API_KEY"].strip()
    t0 = time.perf_counter()
    r = httpx.get(base + "/models", headers={"Authorization": "Bearer " + key}, timeout=timeout_s)
    text = r.text.replace(key, "***") if key else r.text
    try:
        payload: Any = json.loads(text)
    except json.JSONDecodeError:
        payload = text[:2000]
    return {"http_status": r.status_code, "latency_s": round(time.perf_counter() - t0, 3), "response": payload}


class DeepSeekClient:
    def __init__(
        self,
        cfg: dict[str, str],
        *,
        run_name: str,
        archive_dir: Path,
        cache_path: Path,
        budget_cap_cny: float,
        max_concurrency: int = 4,
        max_retries: int = 5,
        read_timeout_s: float = 120.0,
    ) -> None:
        self.model = cfg["LLM_MODEL"].strip()
        if self.model not in PRICE_PER_M_TOKENS:
            raise ValueError(f"价格表里没有模型 {self.model}，做不了预算护栏，请先核对官方定价页")
        self._key = cfg["LLM_API_KEY"].strip()  # 只放在内存里，不写日志、不存档
        self.base_url = validate_base_url(cfg["LLM_BASE_URL"])
        self.run_name = run_name
        self.archive_dir = Path(archive_dir)
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        self.cache_path = Path(cache_path)
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.budget_cap_cny = float(budget_cap_cny)
        self._max_retries = max_retries
        self._sem = threading.BoundedSemaphore(max_concurrency)
        self._archive_lock = threading.Lock()
        self._budget_lock = threading.Lock()
        self._stats_lock = threading.Lock()
        self._local = threading.local()
        self._archive_file = None
        self._archive_part = 1
        self._seq = 0

        self.spent_before_run_cny, self.spent_before_run_peak_cny, self.calls_before_run = spent_so_far(self.archive_dir)
        self.spent_cny = 0.0            # 本次运行真实调用按时段价的费用（预算护栏看这个数）
        self.spent_peak_cny = 0.0       # 本次运行真实调用全按高峰价折算的费用（只作参考）
        self._reserved_cny = 0.0        # 在途请求的最坏估计
        self.n_api_calls = 0
        self.n_cache_hits = 0
        self.n_errors_archived = 0
        self.tokens = {"prompt": 0, "cache_hit": 0, "completion": 0}
        self.started_at = datetime.now(BJT)
        self._http = httpx.Client(timeout=httpx.Timeout(connect=10.0, read=read_timeout_s, write=30.0, pool=30.0))

    # ---------- 对外接口 ----------

    def _body(self, messages: list[dict[str, str]], max_tokens: int) -> dict:
        return {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
            "stream": False,
            "thinking": {"type": "disabled"},
        }

    def peek(self, messages: list[dict[str, str]], max_tokens: int) -> str | None:
        """只查内容缓存，不发请求。缓存里有同样内容的请求，就返回当时响应里模型的正文，否则返回 None。"""
        row = self._cache_conn().execute(
            "SELECT response_raw FROM llm_cache WHERE fp = ?",
            (request_fingerprint(self.model, self._body(messages, max_tokens)),),
        ).fetchone()
        if row is None:
            return None
        try:
            return json.loads(row[0])["choices"][0]["message"].get("content") or ""
        except (ValueError, KeyError, IndexError, TypeError):
            return None

    def chat(self, messages: list[dict[str, str]], max_tokens: int = 32) -> LLMResult:
        """发一次对话请求。内容相同的请求命中缓存时不再发送。"""
        body = self._body(messages, max_tokens)
        fp = request_fingerprint(self.model, body)
        cached_raw = self._cache_get(fp)
        if cached_raw is not None:
            with self._stats_lock:
                self.n_cache_hits += 1
            self._archive("cache", body, cached_raw, 0.0, None, None, fp)
            return self._make_result(cached_raw, "cache", 0.0)
        with self._sem:
            return self._request_with_retry(body, fp)

    def summary(self) -> dict[str, Any]:
        with self._stats_lock:
            return {
                "run_name": self.run_name,
                "provider": "DeepSeek 在线 API（OpenAI 兼容格式）",
                "base_url": self.base_url,
                "model_requested": self.model,
                "thinking": "disabled",
                "temperature": 0,
                "started_at_bjt": self.started_at.isoformat(timespec="seconds"),
                "finished_at_bjt": datetime.now(BJT).isoformat(timespec="seconds"),
                "n_api_calls": self.n_api_calls,
                "n_cache_hits": self.n_cache_hits,
                "n_errors_archived": self.n_errors_archived,
                "tokens": dict(self.tokens),
                "cost_this_run_by_time_cny": round(self.spent_cny, 6),
                "cost_this_run_all_peak_cny": round(self.spent_peak_cny, 6),
                "spent_before_run_by_time_cny": round(self.spent_before_run_cny, 6),
                "budget_cap_cny": self.budget_cap_cny,
            }

    def close(self) -> None:
        with self._archive_lock:
            if self._archive_file is not None:
                self._archive_file.close()
                self._archive_file = None
        self._http.close()

    # ---------- 请求与重试 ----------

    def _request_with_retry(self, body: dict, fp: str) -> LLMResult:
        n_chars = len(json.dumps(body["messages"], ensure_ascii=False))
        worst = self._worst_case_cost(n_chars, int(body["max_tokens"]))
        self._budget_reserve(worst)
        committed = False
        try:
            for attempt in range(self._max_retries + 1):
                t0 = time.perf_counter()
                try:
                    resp = self._http.post(
                        self.base_url + "/chat/completions",
                        headers={"Authorization": "Bearer " + self._key, "Content-Type": "application/json"},
                        content=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                    )
                except httpx.TransportError as exc:
                    latency = time.perf_counter() - t0
                    self._archive("api_error", body, f"{type(exc).__name__}: {exc}", latency, None, None, fp)
                    if attempt == self._max_retries:
                        raise LLMError(f"网络错误，已重试 {attempt} 次：{exc}") from exc
                    self._backoff(attempt, None)
                    continue
                latency = time.perf_counter() - t0
                if resp.status_code == 200:
                    raw = self._redact(resp.text)
                    try:
                        data = json.loads(raw)
                        message = data["choices"][0]["message"]
                        usage = data.get("usage") or {}
                    except (ValueError, KeyError, IndexError, TypeError) as exc:
                        self._archive("api_error", body, raw, latency, 200, None, fp)
                        raise LLMError("响应不是预期的 JSON 结构") from exc
                    if message.get("reasoning_content"):
                        self._archive("api_error", body, raw, latency, 200, usage, fp)
                        raise LLMError("模型返回了 reasoning_content，说明思考模式没有关掉，已停止")
                    cost_pk = cost_cny(usage, self.model, peak=True)
                    cost_tm = cost_cny(usage, self.model, is_peak(datetime.now(BJT)))
                    self._budget_commit(worst, cost_pk, cost_tm)
                    committed = True
                    self._cache_put(fp, raw)
                    self._archive("api", body, raw, latency, 200, usage, fp, (cost_pk, cost_tm))
                    with self._stats_lock:
                        self.n_api_calls += 1
                        self.tokens["prompt"] += int(usage.get("prompt_tokens", 0))
                        self.tokens["cache_hit"] += int(usage.get("prompt_cache_hit_tokens") or 0)
                        self.tokens["completion"] += int(usage.get("completion_tokens", 0))
                    return self._make_result(raw, "api", latency)
                text = self._redact(resp.text)
                self._archive("api_error", body, text, latency, resp.status_code, None, fp)
                if resp.status_code in RETRYABLE_STATUS and attempt < self._max_retries:
                    self._backoff(attempt, resp.headers.get("Retry-After"))
                    continue
                raise LLMError(f"HTTP {resp.status_code}：{text[:300]}")
            raise LLMError("重试次数用完")
        finally:
            if not committed:
                self._budget_release(worst)

    def _backoff(self, attempt: int, retry_after: str | None) -> None:
        wait_s: float | None = None
        if retry_after:
            try:
                wait_s = float(retry_after)
            except ValueError:
                wait_s = None
        if wait_s is None:
            wait_s = min(60.0, 2.0 * (2 ** attempt))
        time.sleep(wait_s * (1.0 + secrets.randbelow(26) / 100.0))

    # ---------- 预算护栏 ----------

    def _worst_case_cost(self, n_chars: int, max_tokens: int) -> float:
        """这次请求最坏要花多少钱：输入全部按缓存未命中、输出用满 max_tokens，按当前时段的单价。"""
        p = PRICE_PER_M_TOKENS[self.model]["peak" if is_peak(datetime.now(BJT)) else "off_peak"]
        return (TOKENS_PER_CHAR_UPPER * n_chars * p["cache_miss"] + max_tokens * p["output"]) / 1e6

    def _budget_reserve(self, worst: float) -> None:
        with self._budget_lock:
            used = self.spent_before_run_cny + self.spent_cny + self._reserved_cny
            if used + worst > self.budget_cap_cny:
                raise BudgetExceeded(
                    f"已用 {used:.4f} 元，这次请求最坏要 {worst:.4f} 元，会超过预算 {self.budget_cap_cny} 元，没有发送"
                )
            self._reserved_cny += worst

    def _budget_commit(self, worst: float, cost_pk: float, cost_tm: float) -> None:
        with self._budget_lock:
            self._reserved_cny -= worst
            self.spent_cny += cost_tm
            self.spent_peak_cny += cost_pk

    def _budget_release(self, worst: float) -> None:
        with self._budget_lock:
            self._reserved_cny -= worst

    # ---------- 缓存 ----------

    def _cache_conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "cache_conn", None)
        if conn is None:
            conn = sqlite3.connect(self.cache_path, timeout=30.0)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS llm_cache ("
                "fp TEXT PRIMARY KEY, response_raw TEXT NOT NULL, created_ts TEXT NOT NULL)"
            )
            self._local.cache_conn = conn
        return conn

    def _cache_get(self, fp: str) -> str | None:
        row = self._cache_conn().execute("SELECT response_raw FROM llm_cache WHERE fp = ?", (fp,)).fetchone()
        return row[0] if row else None

    def _cache_put(self, fp: str, response_raw: str) -> None:
        conn = self._cache_conn()
        with conn:
            conn.execute(
                "INSERT OR IGNORE INTO llm_cache (fp, response_raw, created_ts) VALUES (?, ?, ?)",
                (fp, response_raw, datetime.now(BJT).isoformat(timespec="seconds")),
            )

    # ---------- 存档 ----------

    def _archive(
        self,
        source: str,
        body: dict,
        response_raw: str,
        latency_s: float,
        http_status: int | None,
        usage: dict | None,
        fp: str,
        cost: tuple[float, float] | None = None,
    ) -> None:
        rec = {
            "seq": None,
            "ts_bj": datetime.now(BJT).isoformat(timespec="milliseconds"),
            "run": self.run_name,
            "source": source,
            "request": body,
            "http_status": http_status,
            "latency_s": round(latency_s, 4),
            "response_raw": response_raw,
            "usage": usage,
            "cost_cny": None
            if cost is None
            else {"by_time_of_day": round(cost[1], 8), "all_peak": round(cost[0], 8)},
            "cache_fp": fp,
        }
        line = json.dumps(rec, ensure_ascii=False)
        with self._archive_lock:
            if self._archive_file is None or self._archive_file.tell() >= ARCHIVE_ROTATE_BYTES:
                if self._archive_file is not None:
                    self._archive_file.close()
                name = f"{self.run_name}.jsonl" if self._archive_part == 1 else f"{self.run_name}.part{self._archive_part:02d}.jsonl"
                self._archive_file = open(self.archive_dir / name, "a", encoding="utf-8")
                self._archive_part += 1
            self._seq += 1
            rec_line = line.replace('"seq": null', f'"seq": {self._seq}', 1)
            self._archive_file.write(rec_line + "\n")
            self._archive_file.flush()

    def _make_result(self, raw: str, source: str, latency_s: float) -> LLMResult:
        data = json.loads(raw)
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        usage = data.get("usage") or {}
        return LLMResult(
            content=message.get("content") or "",
            finish_reason=choice.get("finish_reason"),
            usage=usage,
            source=source,
            # 缓存命中时这两个费用是原次调用的，只作参考，不会再计入预算
            cost_all_peak=cost_cny(usage, self.model, peak=True),
            cost_by_time=cost_cny(usage, self.model, is_peak(datetime.now(BJT))),
            latency_s=latency_s,
            model_reported=data.get("model"),
        )

    def _redact(self, text: str) -> str:
        if self._key and self._key in text:
            text = text.replace(self._key, "***")
        return re.sub(r"sk-[A-Za-z0-9]{20,}", "sk-***", text)
