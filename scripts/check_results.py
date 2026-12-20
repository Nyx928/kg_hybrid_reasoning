"""全量实验跑完后的自检：逐项核对，有任何一项对不上就以非零状态退出。

  1 账本        从存档重新汇总每个运行名的真实调用数、token 和费用（和 audit_archive.py 用同一个函数）
  2 token 对账  各阶段汇总 JSON 里记录的客户端用量（calibration / main / noise / curve 的 llm 字段）之和，
                应当等于存档里对应运行名的真实调用 token 之和；逐题记录里各系统的大模型 token 之和也应当等于它
  3 逐题齐全    每个接大模型的系统在测试集上每道题都有一条记录（MCTS 按种子数），没有未完成的题，没有提前停止
  4 解析失败    解析失败的请求和候选组各占多少
  5 判断质量    大模型判断对照金标：误杀率（判为不合法的金标组 / 有大模型判断的组）、误放率
用法：python -I scripts/check_results.py [--dataset medical,metaqa]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK
    _s.reconfigure(encoding="utf-8")

import argparse
import json
from collections import Counter

from kgreason.config import RESULTS_DIR

FULL = RESULTS_DIR / "full"
LLM_SYSTEMS = ("A*-GA+LLM", "A*-GA+LLM+CT", "A*-GA+LLM+Cal", "Hybrid", "MCTS-GA+LLM", "MCTS-Hybrid", "A*-GA+LLM-soft")
NOISE_SYSTEMS = ("A*-GA+LLM", "A*-GA+LLM+CT", "Hybrid")


def read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def read_rows(p: Path) -> list[dict]:
    out = []
    if p.is_file():
        with p.open(encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    return out


def archive_totals(runs: list[str]) -> dict:
    """存档里若干运行名的真实调用汇总。运行名是客户端的 run_name（run_full 的存档文件名就是它）。"""
    tot = Counter()
    cost = 0.0
    for run in runs:
        for p in sorted((RESULTS_DIR / "api_archive").glob(f"{run}*.jsonl")):
            with p.open(encoding="utf-8") as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if rec.get("run") != run:
                        continue
                    if rec.get("source") == "api":
                        u = rec.get("usage") or {}
                        tot["api_calls"] += 1
                        tot["prompt"] += int(u.get("prompt_tokens", 0))
                        tot["cache_hit"] += int(u.get("prompt_cache_hit_tokens") or 0)
                        tot["completion"] += int(u.get("completion_tokens", 0))
                        cost += float((rec.get("cost_cny") or {}).get("by_time_of_day", 0.0))
                    elif rec.get("source") == "cache":
                        tot["cache"] += 1
    tot["cost"] = round(cost, 8)
    return dict(tot)


def check_dataset(ds: str, runs: list[str] | None, problems: list[str]) -> dict:
    d = FULL / ds
    stage_files = {"calib": "calibration.json", "main": "main.json", "noise": "noise.json", "curve": "curve.json",
                   "heldout": "heldout.json"}
    client_sum = Counter()
    row_sum = Counter()
    report: dict = {}
    for stage, fname in stage_files.items():
        j = read_json(d / fname)
        if j is None:
            problems.append(f"{ds}/{stage}: 没有汇总文件 {fname}")
            continue
        llm = j.get("llm") or {}
        for k in ("api_calls", "cache_hits"):
            client_sum[k] += llm.get(k, 0)
        for k in ("prompt", "cache_hit", "completion"):
            client_sum["tokens_" + k] += (llm.get("tokens") or {}).get(k, 0)
        client_sum["cost"] += llm.get("cost_by_time_cny", 0.0)
        # 逐题记录
        if stage == "calib":
            recs = read_rows(d / "calibration_records.jsonl")
            if not j.get("complete"):
                problems.append(f"{ds}/calib: calibration.json 标记为未完成")
            for r in recs:
                u = r.get("llm_usage") or {}
                row_sum["api_calls"] += u.get("api_calls", 0)
                row_sum["cache_hits"] += u.get("cache_hits", 0)
                row_sum["tokens_prompt"] += u.get("tokens_prompt_tokens", 0)
                row_sum["tokens_cache_hit"] += u.get("tokens_cache_hit", 0)
                row_sum["tokens_completion"] += u.get("tokens_completion_tokens", 0)
            report["calib"] = {"n_questions": len(recs), "n_records": j.get("n_records"), "complete": j.get("complete"),
                               "parse_fail_requests": (j.get("llm") or {}).get("errors", 0)}
            u = Counter()
            for r in recs:
                u.update(r.get("llm_usage") or {})
            report["calib"].update({"api_calls": u.get("api_calls", 0), "cache_hits": u.get("cache_hits", 0),
                                    "parse_fail_requests": u.get("parse_fail_requests", 0),
                                    "parse_fail_groups": u.get("parse_fail_groups", 0), "calls_capped": u.get("calls_capped", 0)})
        else:
            systems = j["systems"]
            if stage == "noise":                 # noise.json 是 {p: {系统名: 结果}}，先摊平
                systems = {f"{name}@p{p}": r for p, d_ in systems.items() for name, r in d_.items()}
            elif stage == "heldout":             # heldout.json 是 {系统名: {版本: 结果}}；沿用主对比记录的版本不再数一遍
                systems = {f"{name}@{variant}": r for name, d_ in systems.items() for variant, r in d_.items()
                           if not (isinstance(r, dict) and r.get("reused_from"))}
            per: dict = {}
            for name, r in systems.items():
                if not isinstance(r, dict) or "summary" not in r:
                    continue
                s = r["summary"]
                n_expected = s["n_rows"] + r.get("n_pending", 0)
                if r.get("n_pending"):
                    problems.append(f"{ds}/{stage}/{name}: 有 {r['n_pending']} 道题没有完成")
                st = r.get("stopped") or {}
                if st.get("budget") or st.get("error") or st.get("unexpected"):
                    problems.append(f"{ds}/{stage}/{name}: 提前停止 {st}")
                rows = read_rows(RESULTS_DIR / r["rows_file"]) if r.get("rows_file") else []
                if len(rows) != s["n_rows"]:
                    problems.append(f"{ds}/{stage}/{name}: 汇总里 {s['n_rows']} 行，逐题文件里 {len(rows)} 行")
                u = Counter()
                for row in rows:
                    lu = row.get("llm_usage") or {}
                    u.update(lu)
                    row_sum["api_calls"] += lu.get("api_calls", 0)
                    row_sum["cache_hits"] += lu.get("cache_hits", 0)
                    row_sum["tokens_prompt"] += lu.get("tokens_prompt_tokens", 0)
                    row_sum["tokens_cache_hit"] += lu.get("tokens_cache_hit", 0)
                    row_sum["tokens_completion"] += lu.get("tokens_completion_tokens", 0)
                jd = s.get("judge") or {}
                per[name] = {"n_rows": s["n_rows"], "accuracy": round(s.get("acc_mean", s["accuracy"]), 4),
                             "api_calls": u.get("api_calls", 0), "cache_hits": u.get("cache_hits", 0),
                             "parse_fail_requests": u.get("parse_fail_requests", 0), "parse_fail_groups": u.get("parse_fail_groups", 0),
                             "groups_with_llm": jd.get("llm_groups_raw", 0),
                             "raw_deny_gold": jd.get("raw_deny_gold", 0), "raw_deny_gold_rate": jd.get("raw_deny_gold_rate"),
                             "raw_approve_nongold": jd.get("raw_approve_nongold", 0),
                             "raw_approve_nongold_rate": jd.get("raw_approve_nongold_rate"),
                             "filtered_gold": jd.get("filtered_gold", 0), "flags": jd.get("flags", 0), "rescued": jd.get("rescued", 0)}
            report[stage] = per
    report["client_sum"] = dict(client_sum)
    report["row_sum"] = dict(row_sum)
    # 对账
    for a, b in (("api_calls", "api_calls"), ("cache_hits", "cache_hits"), ("tokens_prompt", "tokens_prompt"),
                 ("tokens_cache_hit", "tokens_cache_hit"), ("tokens_completion", "tokens_completion")):
        if client_sum.get(a, 0) != row_sum.get(b, 0):
            problems.append(f"{ds}: 各系统逐题记录之和 {b}={row_sum.get(b, 0)} 与客户端计数 {a}={client_sum.get(a, 0)} 对不上")
    if runs:
        arch = archive_totals(runs)
        report["archive"] = arch
        for a, b in (("api_calls", "api_calls"), ("prompt", "tokens_prompt"), ("cache_hit", "tokens_cache_hit"),
                     ("completion", "tokens_completion")):
            if arch.get(a, 0) != client_sum.get(b, 0):
                problems.append(f"{ds}: 存档 {a}={arch.get(a, 0)} 与各阶段客户端计数之和 {b}={client_sum.get(b, 0)} 对不上")
        if abs(arch.get("cost", 0.0) - client_sum.get("cost", 0.0)) > 1e-6:
            problems.append(f"{ds}: 存档费用 {arch.get('cost')} 与各阶段费用之和 {client_sum.get('cost')} 对不上")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="全量实验自检")
    ap.add_argument("--dataset", default="medical,metaqa")
    ap.add_argument("--run", default="", help="存档运行名，和 --dataset 一一对应；一个数据集有多个运行名时用 + 连接。留空就不和存档对账")
    args = ap.parse_args()
    datasets = [x for x in args.dataset.split(",") if x]
    runs: list = []
    for x in args.run.split(","):
        if x:
            runs.append([r for r in x.split("+") if r])
    runs += [None] * (len(datasets) - len(runs))
    problems: list[str] = []
    out = {}
    for ds, run in zip(datasets, runs):
        out[ds] = check_dataset(ds, run, problems)
        print(f"==== {ds} ====")
        print("  校准阶段：", out[ds].get("calib"))
        for stage in ("main", "noise", "curve", "heldout"):
            for name, s in (out[ds].get(stage) or {}).items():
                print(f"  {stage:5s} {name:16s} 行数={s['n_rows']} acc={s['accuracy']} 真实调用={s['api_calls']} 缓存={s['cache_hits']} "
                      f"解析失败请求/组={s['parse_fail_requests']}/{s['parse_fail_groups']} 大模型组={s['groups_with_llm']} "
                      f"误杀={s['raw_deny_gold']}({s['raw_deny_gold_rate']}) 误放={s['raw_approve_nongold']}({s['raw_approve_nongold_rate']}) "
                      f"检索筛掉金标组={s['filtered_gold']} 标记={s['flags']} 保留={s['rescued']}")
        print("  客户端计数之和：", out[ds]["client_sum"])
        print("  逐题记录之和：  ", out[ds]["row_sum"])
        if out[ds].get("archive"):
            print("  存档汇总：      ", out[ds]["archive"])
    if problems:
        print("\n发现的问题：")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    print("\n全部检查通过")


if __name__ == "__main__":
    main()
