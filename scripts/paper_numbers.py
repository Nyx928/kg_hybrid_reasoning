"""把论文里要用的全部数字从 results/ 下的结果文件里算出来，写成 results/paper_numbers.json。
论文（scripts/build_paper.py）只从这个文件取数；每个数字都记着它来自哪个结果文件的哪个字段，
这也是"论文数字—结果文件"对照表（results/paper_number_map.md）的来源。
不产生任何新的实验数据，只做汇总。
用法：python -I scripts/paper_numbers.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK
    _s.reconfigure(encoding="utf-8")

import json
import statistics
from collections import Counter

from kgreason.config import DATA_DIR, RESULTS_DIR
from kgreason.llm import spent_so_far

FULL = RESULTS_DIR / "full"
DATASETS = ("medical", "metaqa")
BASELINES = ("BFS", "A*-hand", "A*-GA", "MCTS-hand", "MCTS-GA")
LLM_SYSTEMS = ("A*-GA+LLM", "A*-GA+LLM+CT", "A*-GA+LLM+Cal", "Hybrid", "MCTS-GA+LLM", "MCTS-Hybrid", "A*-GA+LLM-soft")
JUDGE_KEYS = ("llm_groups", "llm_groups_raw", "raw_approve_gold", "raw_approve_nongold", "raw_deny_gold", "raw_deny_nongold",
              "final_deny_gold", "final_approve_nongold", "flags", "flags_true", "rescued", "rescued_true",
              "filtered_groups", "filtered_gold")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def read_rows_path(p: Path) -> list[dict]:
    if not p.is_file():
        return []
    out = []
    with p.open(encoding="utf-8") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def read_rows(ds: str, fname: str) -> list[dict]:
    return read_rows_path(FULL / ds / "rows" / fname)


def safe(name: str) -> str:
    return name.replace("*", "star")        # 和 run_full.safe_name 一致：Windows 文件名里不能有 *


def rows_name(stage: str, system: str) -> str:
    return f"{stage}__{safe(system)}.jsonl"


def system_numbers(summary: dict, rows: list[dict]) -> dict:
    """一个系统在测试集上的各项数字。summary 来自阶段汇总 JSON，rows 是逐题记录（用来补汇总里没有的计数）。"""
    out = {
        "n": summary["n_rows"],
        "accuracy": summary.get("acc_mean", summary["accuracy"]),
        "acc_std": summary.get("acc_std"),
        "avg_expanded": summary["avg_expanded"],
        "redundant_ratio": summary["redundant_ratio"],
        "not_found": summary["not_found"],
        "avg_time_s": summary["avg_time_s"],
        "by_hop": summary["by_hop"],
    }
    usage = summary.get("llm_usage") or {}
    out["llm_usage"] = usage
    out["requests_per_question"] = summary.get("requests_per_question")
    # 判断对照金标的计数从逐题记录里加总（汇总 JSON 只在有大模型判断时才带这一项，只靠检索筛的系统就没有）
    js: Counter = Counter()
    for r in rows:
        js.update(r.get("judge_stats") or {})
    if js:
        out["judge"] = {**{k: 0 for k in JUDGE_KEYS}, **{k: v for k, v in js.items() if v}}
        out["judge"]["raw_deny_gold_rate"] = js["raw_deny_gold"] / js["llm_groups_raw"] if js["llm_groups_raw"] else None
        out["judge"]["raw_approve_nongold_rate"] = js["raw_approve_nongold"] / js["llm_groups_raw"] if js["llm_groups_raw"] else None
    extra: Counter = Counter()
    for r in rows:
        for k in ("noise_flips", "calls_capped", "parse_fail_requests", "parse_fail_groups", "api_requests",
                  "api_calls", "cache_hits", "peek_hits", "memo_hits", "groups_judged", "groups_unasked",
                  "groups_skipped_single"):
            extra[k] += (r.get("llm_usage") or {}).get(k, 0)
    out["counters"] = {k: v for k, v in extra.items() if v}
    if rows:
        per_q = [(r.get("llm_usage") or {}).get("api_calls", 0) + (r.get("llm_usage") or {}).get("cache_hits", 0) for r in rows]
        out["calls_per_question_mean"] = sum(per_q) / len(per_q)
        out["calls_per_question_max"] = max(per_q)
        out["n_questions_capped"] = sum(1 for r in rows if (r.get("llm_usage") or {}).get("calls_capped"))
    return out


def dataset_block(ds: str) -> dict:
    b: dict = {}
    b["ga"] = read_json(FULL / ds / "ga.json")
    b["casebase"] = read_json(FULL / ds / "casebase.json")
    cal = read_json(FULL / ds / "calibration.json")
    b["calibration"] = cal
    base = read_json(FULL / ds / "baseline.json")
    b["baseline"] = {}
    if base:
        for name in BASELINES:
            rows = read_rows(ds, rows_name("baseline", name))
            b["baseline"][name] = system_numbers(base["systems"][name]["summary"], rows)
        b["baseline_meta"] = {k: base[k] for k in ("budget", "mcts_iters", "mcts_seeds", "n_test", "theta_hand", "theta_ga")}
    main = read_json(FULL / ds / "main.json")
    b["main"] = {}
    if main:
        for name in LLM_SYSTEMS:
            r = main["systems"].get(name)
            if r and r.get("summary"):
                b["main"][name] = system_numbers(r["summary"], read_rows(ds, rows_name("main", name)))
        b["main_meta"] = {k: main.get(k) for k in ("budget", "cap_per_question", "mcts_iters", "llm_mcts_seeds", "n_test",
                                                   "theta_ga", "llm_weight_uncalibrated", "calibrator")}
    noise = read_json(FULL / ds / "noise.json")
    b["noise"] = {}
    if noise:
        b["noise_meta"] = {k: noise.get(k) for k in ("noise_p", "n_questions", "cap_per_question")}
        for p, systems in noise["systems"].items():
            b["noise"][p] = {}
            for name, r in systems.items():
                if r and r.get("summary"):
                    b["noise"][p][name] = system_numbers(r["summary"], read_rows(ds, rows_name(f"noise_p{p}", name)))
    curve = read_json(FULL / ds / "curve.json")
    b["curve"] = {}
    if curve:
        b["curve_meta"] = {k: curve.get(k) for k in ("sizes", "n_questions")}
        for n, r in curve["systems"].items():
            if r and r.get("summary"):
                b["curve"][n] = system_numbers(r["summary"], read_rows(ds, rows_name(f"curve_n{n}", "Hybrid")))
    held = read_json(FULL / ds / "heldout.json")
    if held:
        b["heldout_meta"] = {k: held.get(k) for k in ("n_test", "cap_per_question")}
        b["heldout"] = {}
        for name, vars_ in held["systems"].items():
            b["heldout"][name] = {}
            for variant, v in vars_.items():
                if isinstance(v, dict) and v.get("summary"):
                    rows = read_rows_path(RESULTS_DIR / v["rows_file"]) if v.get("rows_file") else []
                    b["heldout"][name][variant] = system_numbers(v["summary"], rows)
    return b


def retrieval_gold_stats() -> dict:
    """对比检索在测试集起点处给金标组的支持度分布（案例库只用训练划分）。用来报告"检索筛子会不会筛掉金标组"。"""
    import numpy as np

    from kgreason.contrastive import ContrastiveRetriever
    from kgreason.datasets import load_dataset, split
    from kgreason.evaluate import gold_group_keys
    from kgreason.search import start_state

    out = {}
    for ds in DATASETS:
        kg, questions, rel_sim_fn, _glossary = load_dataset(ds)
        train, _val, test = (split(questions, s) for s in ("train", "val", "test"))
        theta = (read_json(FULL / ds / "ga.json") or {}).get("theta")
        if theta is None:
            continue
        ret = ContrastiveRetriever(kg, list(kg.relations), rel_sim_fn)
        ret.collect(train, theta, max_expanded=600)
        sup, none = [], 0
        for q in test:
            st = start_state(q["topic"])
            groups = {g: others for g, others in kg.neighbor_groups(st.entity).items()}
            gold = {g for g in groups if (st.entity, g[0], g[1]) in gold_group_keys(q, kg)}
            sc = ret.score(q, st, list(gold))
            for g in gold:
                if sc[g] is None:
                    none += 1
                else:
                    sup.append(sc[g])
        sup_a = np.array(sup) if sup else np.zeros(0)
        out[ds] = {"n_gold_groups_at_root": len(sup) + none, "n_without_evidence": none,
                   "frac_support_gt_0.8": round(float((sup_a > 0.8).mean()), 4) if len(sup_a) else None,
                   "frac_support_lt_0.2": round(float((sup_a < 0.2).mean()), 4) if len(sup_a) else None}
    return out


def main() -> None:
    N: dict = {"datasets": {}, "sources": {}}
    for ds in DATASETS:
        N["datasets"][ds] = dataset_block(ds)
    N["retrieval_root_gold"] = retrieval_gold_stats()
    N["mcts_memo_diagnostic"] = read_json(FULL / "mcts_memo_diagnostic.json")
    # 数据集概况（来自 data/ 下的摘要文件，它们由 build_medical.py / prepare_metaqa.py 生成）
    med = read_json(DATA_DIR / "medical" / "summary.json")
    mq = read_json(DATA_DIR / "metaqa" / "summary.json")
    N["data"] = {"medical": med, "metaqa": mq, "metaqa_provenance": read_json(DATA_DIR / "metaqa_provenance.json")}
    # 账本：从存档重新汇总（和 scripts/audit_archive.py 同一个函数）
    by_time, all_peak, n_calls = spent_so_far(RESULTS_DIR / "api_archive")
    tokens: Counter = Counter()
    per_run: Counter = Counter()
    for p in sorted((RESULTS_DIR / "api_archive").glob("*.jsonl")):
        with p.open(encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                per_run[rec.get("run")] += 1
                if rec.get("source") == "api":
                    u = rec.get("usage") or {}
                    tokens["prompt"] += int(u.get("prompt_tokens", 0))
                    tokens["cache_hit"] += int(u.get("prompt_cache_hit_tokens") or 0)
                    tokens["completion"] += int(u.get("completion_tokens", 0))
    N["api"] = {"real_calls": n_calls, "cost_by_time_cny": round(by_time, 6), "cost_all_peak_cny": round(all_peak, 6),
                "tokens": dict(tokens), "records_by_run": dict(per_run)}
    out = RESULTS_DIR / "paper_numbers.json"
    out.write_text(json.dumps(N, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写入", out)
    for ds in DATASETS:
        b = N["datasets"][ds]
        print(f"==== {ds} ====")
        for stage in ("baseline", "main"):
            for name, s in (b.get(stage) or {}).items():
                if name.endswith("_meta"):
                    continue
                acc = f"{s['accuracy']:.3f}" + (f"±{s['acc_std']:.3f}" if s.get("acc_std") is not None else "")
                u = s.get("llm_usage") or {}
                print(f"  {stage:9s} {name:16s} acc={acc} 扩展={s['avg_expanded']:.1f} 未找到={s['not_found']} "
                      f"真实调用={u.get('api_calls', '-')} 缓存={u.get('cache_hits', '-')}")
        for p, systems in (b.get("noise") or {}).items():
            print("  noise p=" + p, {k: round(v["accuracy"], 3) for k, v in systems.items()})
        print("  curve", {k: round(v["accuracy"], 3) for k, v in (b.get("curve") or {}).items()})
    print("API:", N["api"]["real_calls"], "次真实调用，", N["api"]["cost_by_time_cny"], "元；token", N["api"]["tokens"])


if __name__ == "__main__":
    main()
