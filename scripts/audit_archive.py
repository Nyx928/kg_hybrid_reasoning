"""账本核对：扫描 results/api_archive/ 的存档，重新汇总调用量、token 和费用，并做几项检查。

存档是唯一的账本。这个脚本不信任实验脚本自己的汇总，直接从存档逐条重新算，用来核对报告里的数字：
  计数     按来源（api / cache / api_error）计数；真实调用的输入、服务商缓存命中、输出 token；
           按时段价和全按高峰价的费用，并用 pricing.cost_cny 从 usage 重算一遍对照
  合规     每条请求体是否都是 temperature=0、thinking 关闭、非流式；响应里有没有 reasoning_content；
           结束原因分布；调用落在高峰时段还是空闲时段
  解析     按请求里候选组的行数把响应重新解析一遍，统计解析失败，并抽样打印失败和不失败的响应原文
  泄漏     密钥有没有出现在 results/ 或项目文件里。只输出"有没有"和文件名，不输出密钥本身
用法：python -I scripts/audit_archive.py [--run trial_01] [--samples 5]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK：带重音字母的实体名会报错，traceback 的中文路径也会把输出弄乱
    _s.reconfigure(encoding="utf-8")

import argparse
import json
import re
import statistics
from collections import Counter
from datetime import datetime

from kgreason.config import ARCHIVE_DIR, ENV_PATH, PROJECT_ROOT, RESULTS_DIR, load_env, now_bj
from kgreason.datasets import ensure_dir
from kgreason.llm_judge import parse_verdicts
from kgreason.pricing import cost_cny, is_peak

SKIP_DIRS = {".venv", ".git", ".mimosa", "__pycache__", "metaqa_raw"}
TEXT_SUFFIXES = {".json", ".jsonl", ".log", ".md", ".txt", ".py", ".csv", ".html", ".js", ".css", ".toml", ".yml", ".yaml"}
KEY_PATTERN = re.compile(r"sk-[A-Za-z0-9]{20,}")
CANDIDATE_LINE = re.compile(r"(?m)^\d+\. ")


def iter_records(run: str | None):
    for p in sorted(ARCHIVE_DIR.glob("*.jsonl")):
        with p.open(encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if run is None or rec.get("run") == run:
                    yield rec


def audit_run(run: str | None, samples: int) -> dict:
    out: dict = {"run": run or "(全部)", "sources": Counter(), "http_errors": Counter(), "finish_reason": Counter(),
                 "non_compliant_requests": Counter(), "bad_cost_records": 0}
    tokens = Counter()
    cost_time = cost_peak = 0.0
    peak_calls = Counter()
    lat: list[float] = []
    models_reported: Counter = Counter()
    models_requested: Counter = Counter()
    n_groups_total = n_parsed_total = n_legal = 0
    n_fail_requests = 0
    fail_samples, ok_samples = [], []
    reasoning_tokens = 0
    first_ts = last_ts = None
    for rec in iter_records(run):
        src = rec.get("source")
        out["sources"][src] += 1
        ts = rec.get("ts_bj")
        if ts:
            first_ts = ts if first_ts is None or ts < first_ts else first_ts
            last_ts = ts if last_ts is None or ts > last_ts else last_ts
        body = rec.get("request") or {}
        models_requested[body.get("model", "?")] += 1
        if body.get("temperature") != 0:
            out["non_compliant_requests"]["temperature_not_0"] += 1
        if body.get("thinking") != {"type": "disabled"}:
            out["non_compliant_requests"]["thinking_not_disabled"] += 1
        if body.get("stream") is not False:
            out["non_compliant_requests"]["stream"] += 1
        if src == "api_error":
            out["http_errors"][str(rec.get("http_status"))] += 1
            continue
        if src != "api":
            continue
        usage = rec.get("usage") or {}
        tokens["prompt"] += int(usage.get("prompt_tokens", 0))
        tokens["cache_hit"] += int(usage.get("prompt_cache_hit_tokens") or 0)
        tokens["completion"] += int(usage.get("completion_tokens", 0))
        details = usage.get("completion_tokens_details") or {}
        reasoning_tokens += int(details.get("reasoning_tokens") or 0)
        c = rec.get("cost_cny") or {}
        cost_time += float(c.get("by_time_of_day", 0.0))
        cost_peak += float(c.get("all_peak", 0.0))
        again = cost_cny(usage, body.get("model", ""), peak=True)
        if abs(again - float(c.get("all_peak", 0.0))) > 1e-9:
            out["bad_cost_records"] += 1
        if ts:
            peak_calls["peak" if is_peak(datetime.fromisoformat(ts)) else "off_peak"] += 1
        lat.append(float(rec.get("latency_s", 0.0)))
        try:
            data = json.loads(rec.get("response_raw") or "")
        except ValueError:
            out["finish_reason"]["(响应不是 JSON)"] += 1
            continue
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        models_reported[data.get("model", "?")] += 1
        out["finish_reason"][str(choice.get("finish_reason"))] += 1
        if message.get("reasoning_content"):
            out["non_compliant_requests"]["reasoning_content_present"] += 1
        user_msgs = [m for m in body.get("messages", []) if m.get("role") == "user"]
        n_groups = len(CANDIDATE_LINE.findall(user_msgs[-1]["content"])) if user_msgs else 0
        parsed = parse_verdicts(message.get("content") or "", n_groups)
        fails = [i for i, pv in enumerate(parsed) if pv is None]
        n_groups_total += n_groups
        n_parsed_total += n_groups - len(fails)
        n_legal += sum(1 for pv in parsed if pv is not None and pv[0])
        if fails:
            n_fail_requests += 1
            if len(fail_samples) < samples:
                fail_samples.append({"ts_bj": ts, "n_groups": n_groups, "failed_positions": fails,
                                     "content": (message.get("content") or "")[:400]})
        elif len(ok_samples) < samples:
            ok_samples.append({"ts_bj": ts, "n_groups": n_groups, "content": (message.get("content") or "")[:400]})
    out["tokens"] = dict(tokens)
    out["reasoning_tokens_billed"] = reasoning_tokens
    out["cost_cny"] = {"by_time_of_day": round(cost_time, 6), "all_peak": round(cost_peak, 6)}
    out["calls_by_period"] = dict(peak_calls)
    out["models_requested"] = dict(models_requested)
    out["models_reported"] = dict(models_reported)
    out["first_call_bjt"], out["last_call_bjt"] = first_ts, last_ts
    if lat:
        lat.sort()
        out["latency_s"] = {"n": len(lat), "mean": round(statistics.mean(lat), 3), "p50": round(lat[len(lat) // 2], 3),
                            "p95": round(lat[int(len(lat) * 0.95) - 1], 3), "max": round(lat[-1], 3)}
    out["parse"] = {"groups": n_groups_total, "parsed": n_parsed_total, "legal": n_legal,
                    "requests_with_fail": n_fail_requests}
    out["fail_samples"], out["ok_samples"] = fail_samples, ok_samples
    out["sources"] = dict(out["sources"])
    out["http_errors"] = dict(out["http_errors"])
    out["finish_reason"] = dict(out["finish_reason"])
    out["non_compliant_requests"] = dict(out["non_compliant_requests"])
    return out


def scan_secret(key: str) -> dict:
    """在项目文件里找密钥。只返回扫描了多少文件、哪些文件命中。"""
    n_files = 0
    hits_key, hits_pattern = [], []
    for p in PROJECT_ROOT.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        n_files += 1
        if key and key in text:
            hits_key.append(str(p.relative_to(PROJECT_ROOT)))
        elif KEY_PATTERN.search(text):
            hits_pattern.append(str(p.relative_to(PROJECT_ROOT)))
    return {"files_scanned": n_files, "files_containing_key": hits_key, "files_with_key_like_pattern": hits_pattern}


def main() -> None:
    ap = argparse.ArgumentParser(description="从存档重新汇总并核对")
    ap.add_argument("--run", default="", help="只核对这个运行名；留空核对全部")
    ap.add_argument("--samples", type=int, default=5, help="每个类别抽样打印几条响应原文")
    ap.add_argument("--env", default=str(ENV_PATH))
    args = ap.parse_args()

    runs = sorted({rec.get("run") for rec in iter_records(None)})
    print("存档里的运行名：", runs)
    results = []
    for run in ([args.run] if args.run else runs):
        r = audit_run(run, args.samples)
        results.append(r)
        print(f"==== {r['run']} ====")
        print(f"  调用时间（北京时间）：{r['first_call_bjt']} 至 {r['last_call_bjt']}；按时段：{r['calls_by_period']}")
        print(f"  按来源计数：{r['sources']}；错误响应的状态码：{r['http_errors']}")
        print(f"  真实调用的 token：输入 {r['tokens'].get('prompt', 0)}（服务商缓存命中 {r['tokens'].get('cache_hit', 0)}），"
              f"输出 {r['tokens'].get('completion', 0)}；计费的思考 token {r['reasoning_tokens_billed']}")
        print(f"  费用（元）：按时段价 {r['cost_cny']['by_time_of_day']}，全按高峰价 {r['cost_cny']['all_peak']}；"
              f"重算对不上的记录 {r['bad_cost_records']} 条")
        print(f"  延迟（秒）：{r.get('latency_s', '（没有真实调用）')}")
        print(f"  请求的模型：{r['models_requested']}；响应报告的模型：{r['models_reported']}；结束原因：{r['finish_reason']}")
        print(f"  不合规的请求：{r['non_compliant_requests'] or '无'}")
        p = r["parse"]
        print(f"  解析：候选组 {p['groups']}，解析成功 {p['parsed']}，判为合法 {p['legal']}，有解析失败的请求 {p['requests_with_fail']}")
        for s in r["fail_samples"]:
            print("    [解析失败]", s["ts_bj"], f"组数 {s['n_groups']} 失败位置 {s['failed_positions']}", repr(s["content"]))
        for s in r["ok_samples"]:
            print("    [正常]", s["ts_bj"], f"组数 {s['n_groups']}", repr(s["content"]))
    if len(results) > 1:
        tot = {"api": sum(r["sources"].get("api", 0) for r in results),
               "cost_by_time": round(sum(r["cost_cny"]["by_time_of_day"] for r in results), 6),
               "cost_all_peak": round(sum(r["cost_cny"]["all_peak"] for r in results), 6)}
        print(f"==== 合计 ====\n  真实调用 {tot['api']} 次；按时段价 {tot['cost_by_time']} 元，全按高峰价 {tot['cost_all_peak']} 元")

    key = load_env(args.env)["LLM_API_KEY"]
    sec = scan_secret(key)
    print(f"密钥泄漏检查：扫描 {sec['files_scanned']} 个文本文件；含密钥的文件 {sec['files_containing_key'] or '无'}；"
          f"含类似密钥字串（sk-…）的文件 {sec['files_with_key_like_pattern'] or '无'}")

    out_dir = ensure_dir(RESULTS_DIR / "audit")
    name = args.run or "all"
    out = out_dir / f"{name}.json"
    out.write_text(json.dumps({"audited_at_bjt": now_bj().isoformat(timespec="seconds"), "runs": results,
                               "secret_scan": sec}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("核对结果已写入", out)


if __name__ == "__main__":
    main()
