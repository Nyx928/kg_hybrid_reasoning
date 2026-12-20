"""试跑：在不超过 20 道题上真实调用 DeepSeek，量出调用量、token、耗时、费用和判断质量。

题目取自两个数据集训练划分的规范随机顺序（按跳数分层）。这些题之后建案例库和校准时还会用到，
判断结果进了内容缓存就不会重复请求。
每个数据集跑三个系统：
  A*+LLM        大模型判定不合法的组不展开
  MCTS+LLM      同一套判断走一遍 MCTS，判断结果命中缓存
  A*+LLM-soft   不剪枝、只打分，用来在展开过的节点上量"大模型判断得对不对"
加 --dry-run 时不发任何请求，只统计请求条数并估算 token。
用法：python -I scripts/trial.py [--n-medical 10 --n-metaqa 10] [--dry-run] [--workers 4] [--max-cost 1]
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
from concurrent.futures import ThreadPoolExecutor

from kgreason.config import ARCHIVE_DIR, BUDGET_CAP_CNY, CACHE_PATH, ENV_PATH, RESULTS_DIR, load_env, now_bj
from kgreason.datasets import ensure_dir, load_dataset, split, take_stratified
from kgreason.evaluate import aggregate, run_one
from kgreason.features import HAND_THETA, LLM_WEIGHT_UNCALIBRATED
from kgreason.llm import BudgetExceeded, DeepSeekClient
from kgreason.llm_judge import JudgeFactory
from kgreason.pricing import cost_cny

SYSTEMS = {
    "A*+LLM": ("A*", True),
    "MCTS+LLM": ("MCTS", True),
    "A*+LLM-soft": ("A*", False),
}
THETA = dict(HAND_THETA, llm=LLM_WEIGHT_UNCALIBRATED)
KEEP = ("qid", "hops", "found", "correct", "answer", "expanded", "path", "redundant", "judge_stats", "llm_usage", "time_s")


def est_tokens(s: str) -> int:
    """粗略估算：一个汉字约 1 个 token，其余字符约 4 个字符 1 个 token。"""
    cjk = len(re.findall(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]", s))
    return cjk + (len(s) - cjk) // 4


def run_dataset(dataset: str, n: int, client, dry_run: bool, workers: int, max_cost: float, mcts_iters: int) -> dict:
    kg, questions, rel_sim_fn, glossary = load_dataset(dataset)
    qs = take_stratified(split(questions, "train"), n)
    est = {"requests": 0, "sys_tokens": 0, "user_tokens": 0, "out_tokens": 0}
    stopped = {"budget": False}

    def work(q: dict) -> dict | None:
        if client is not None and client.spent_cny >= max_cost:
            stopped["budget"] = True
            return None
        out = {}
        for name, (system, prune) in SYSTEMS.items():
            factory = JudgeFactory(client, glossary=glossary, prune=prune, dry_run=dry_run,
                                   max_api_calls_per_question=40)
            try:
                row = run_one(kg, q, system, THETA, rel_sim_fn, factory, max_expanded=600,
                              mcts_iters=mcts_iters, mcts_seed=0)
            except BudgetExceeded as exc:
                stopped["budget"] = True
                print("预算护栏触发：", exc)
                return None
            out[name] = {k: row.get(k) for k in KEEP}
            if dry_run:
                for msgs in factory.dry_run_prompts:
                    est["requests"] += 1
                    est["sys_tokens"] += est_tokens(msgs[0]["content"])
                    est["user_tokens"] += est_tokens(msgs[1]["content"])
                    n_groups = len(re.findall(r"(?m)^\d+\. ", msgs[1]["content"]))
                    est["out_tokens"] += 8 * n_groups
        return out

    with ThreadPoolExecutor(max_workers=workers) as ex:
        per_q = [r for r in ex.map(work, qs) if r is not None]
    return {"dataset": dataset, "n": len(per_q), "rows": per_q, "est": est, "stopped_by_budget": stopped["budget"]}


def summarize(result: dict) -> dict:
    out = {"n": result["n"]}
    for name in SYSTEMS:
        rows = [rq[name] for rq in result["rows"]]
        agg = aggregate(rows)
        usage = {}
        for r in rows:
            for k, v in (r.get("llm_usage") or {}).items():
                usage[k] = usage.get(k, 0) + v
        n = max(len(rows), 1)
        out[name] = {
            "accuracy": agg["accuracy"], "avg_expanded": agg["avg_expanded"], "judge": agg.get("judge"),
            "api_calls": usage.get("api_calls", 0), "cache_hits": usage.get("cache_hits", 0),
            "peek_hits": usage.get("peek_hits", 0), "requests_sent": usage.get("api_requests", 0),
            "api_calls_per_question": usage.get("api_calls", 0) / n,
            "tokens_prompt": usage.get("tokens_prompt_tokens", 0),
            "tokens_cache_hit": usage.get("tokens_cache_hit", 0),
            "tokens_completion": usage.get("tokens_completion_tokens", 0),
            "parse_fail_groups": usage.get("parse_fail_groups", 0), "calls_capped": usage.get("calls_capped", 0),
        }
    return out


def archive_latency(run_name: str) -> dict:
    lat, models = [], set()
    for p in sorted(ARCHIVE_DIR.glob(f"{run_name}*.jsonl")):
        with p.open(encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                if rec.get("source") == "api":
                    lat.append(rec["latency_s"])
                    if rec.get("response_raw"):
                        try:
                            models.add(json.loads(rec["response_raw"]).get("model", "?"))
                        except ValueError:
                            pass
    if not lat:
        return {}
    lat.sort()
    return {"n": len(lat), "mean_s": round(statistics.mean(lat), 3),
            "p50_s": round(lat[len(lat) // 2], 3), "p95_s": round(lat[int(len(lat) * 0.95) - 1], 3),
            "max_s": round(lat[-1], 3), "model_reported": sorted(models)}


def main() -> None:
    ap = argparse.ArgumentParser(description="不超过 20 题的试跑")
    ap.add_argument("--n-medical", type=int, default=10)
    ap.add_argument("--n-metaqa", type=int, default=10)
    ap.add_argument("--dry-run", action="store_true", help="不发请求，只统计请求条数和估算 token")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max-cost", type=float, default=1.0, help="这次试跑自己的费用上限（元），到了就停")
    ap.add_argument("--mcts-iters", type=int, default=100)
    ap.add_argument("--run-name", default="")
    ap.add_argument("--env", default=str(ENV_PATH))
    args = ap.parse_args()
    assert args.n_medical + args.n_metaqa <= 20, "试跑不超过 20 题"

    client = None
    run_name = args.run_name or f"trial_{now_bj().strftime('%Y%m%d-%H%M%S')}"
    if not args.dry_run:
        client = DeepSeekClient(load_env(args.env), run_name=run_name, archive_dir=ARCHIVE_DIR,
                                cache_path=CACHE_PATH, budget_cap_cny=BUDGET_CAP_CNY, max_concurrency=args.workers)
        print(f"运行名 {run_name}；开始前累计已用 {client.spent_before_run_cny:.4f} 元 / 上限 {BUDGET_CAP_CNY} 元")

    report: dict = {"run_name": run_name, "started_at_bjt": now_bj().isoformat(timespec="seconds"),
                    "dry_run": args.dry_run, "theta": THETA, "systems": list(SYSTEMS), "datasets": {}}
    for dataset, n in (("medical", args.n_medical), ("metaqa", args.n_metaqa)):
        if n <= 0:
            continue
        print(f"==== {dataset}：{n} 题 ====")
        result = run_dataset(dataset, n, client, args.dry_run, args.workers, args.max_cost, args.mcts_iters)
        summ = summarize(result)
        report["datasets"][dataset] = {"summary": summ, "rows": result["rows"], "stopped_by_budget": result["stopped_by_budget"]}
        if args.dry_run:
            e = result["est"]
            print(f"  预计请求 {e['requests']} 条（平均每题 {e['requests'] / max(result['n'], 1):.1f} 条）；"
                  f"估算输入：固定部分 {e['sys_tokens']}、变化部分 {e['user_tokens']} tokens；输出约 {e['out_tokens']} tokens")
            off = (e["sys_tokens"] * 0.02 + e["user_tokens"] * 1.0 + e["out_tokens"] * 4.0) / 1e6
            peak = (e["sys_tokens"] * 0.04 + e["user_tokens"] * 2.0 + e["out_tokens"] * 8.0) / 1e6
            print(f"  估算费用（固定部分按缓存命中计）：空闲时段约 {off:.3f} 元，高峰时段约 {peak:.3f} 元")
        else:
            for name, s in summ.items():
                if name == "n":
                    continue
                print(f"  {name:12s} acc={s['accuracy']:.2f} 扩展={s['avg_expanded']:.1f} 实际请求={s['requests_sent']} "
                      f"缓存命中={s['cache_hits']} 解析失败组={s['parse_fail_groups']} 判断统计={s['judge']}")

    if not args.dry_run:
        report["llm"] = client.summary()
        report["latency"] = archive_latency(run_name)
        client.close()
        s = report["llm"]
        print(f"实际请求 {s['n_api_calls']} 次，缓存命中 {s['n_cache_hits']} 次；输入 {s['tokens']['prompt']} tokens"
              f"（其中缓存命中 {s['tokens']['cache_hit']}），输出 {s['tokens']['completion']} tokens")
        print(f"耗时与延迟：{report['latency']}")
        print(f"费用：按时段价 {s['cost_this_run_by_time_cny']:.4f} 元（全按高峰价折算是 {s['cost_this_run_all_peak_cny']:.4f} 元）；"
              f"累计 {s['spent_before_run_by_time_cny'] + s['cost_this_run_by_time_cny']:.4f} / {BUDGET_CAP_CNY} 元")
        out_dir = ensure_dir(RESULTS_DIR / "trial")
        out = out_dir / f"{run_name}.json"
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print("试跑结果已写入", out)
    else:
        print("（干跑，没有发出任何请求）")


if __name__ == "__main__":
    main()
