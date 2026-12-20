"""不调用大模型，在三套内核上冒烟：BFS / A*(手工权重) / MCTS(手工权重，多个随机种子)。

目的是检查代码能跑通、量级合理，不是正式实验。结果写到 results/smoke/。
用法：python -I scripts/smoke_no_llm.py --dataset medical|metaqa [--split test] [--limit N]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK：带重音字母的实体名会报错，traceback 的中文路径也会把输出弄乱
    _s.reconfigure(encoding="utf-8")

import argparse
import json

import numpy as np

from kgreason.config import RESULTS_DIR
from kgreason.datasets import canonical_order, ensure_dir, load_dataset, split
from kgreason.evaluate import aggregate, run_one
from kgreason.features import HAND_THETA


def slim(rows: list[dict]) -> list[dict]:
    keep = ("qid", "hops", "found", "answer", "correct", "path", "expanded", "generated",
            "redundant", "time_s", "judge_stats")
    return [{k: r.get(k) for k in keep} for r in rows]


def by_hop(rows: list[dict]) -> dict:
    out = {}
    for h in sorted({r["hops"] for r in rows}):
        sub = [r for r in rows if r["hops"] == h]
        out[str(h)] = {"n": len(sub), "accuracy": float(np.mean([r["correct"] for r in sub])),
                       "avg_expanded": float(np.mean([r["expanded"] for r in sub]))}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="不调大模型的内核冒烟测试")
    ap.add_argument("--dataset", default="medical")
    ap.add_argument("--split", default="test")
    ap.add_argument("--limit", type=int, default=0, help="每个跳数只跑前 N 题（0 表示全部）")
    ap.add_argument("--budget", type=int, default=0, help="每题扩展节点预算（0 用默认值）")
    ap.add_argument("--mcts-iters", type=int, default=100)
    ap.add_argument("--seeds", type=int, default=5, help="MCTS 重复的随机种子数")
    args = ap.parse_args()

    kg, questions, rel_sim_fn, _glossary = load_dataset(args.dataset)
    qs = split(questions, args.split)
    if args.limit:
        picked = []
        for h in sorted({q["hops"] for q in qs}):
            picked.extend([q for q in canonical_order(qs) if q["hops"] == h][: args.limit])
        qs = picked
    budget = args.budget or 3000

    results: dict = {"dataset": args.dataset, "split": args.split, "n": len(qs),
                     "budget": budget, "mcts_iters": args.mcts_iters, "theta": HAND_THETA}
    for name, sysname in (("BFS", "BFS"), ("A*-hand", "A*")):
        rows = [run_one(kg, q, sysname, HAND_THETA, rel_sim_fn, max_expanded=budget) for q in qs]
        results[name] = {"agg": aggregate(rows), "by_hop": by_hop(rows), "rows": slim(rows)}
        a = results[name]["agg"]
        print("%-10s acc=%.3f  exp=%7.1f  冗余=%.2f  未找到=%d  用时/题=%.3fs  分跳数=%s"
              % (name, a["accuracy"], a["avg_expanded"], a["redundant_ratio"], a["not_found"], a["avg_time_s"],
                 {h: round(v["accuracy"], 2) for h, v in results[name]["by_hop"].items()}))

    per_seed = []
    for seed in range(args.seeds):
        rows = [run_one(kg, q, "MCTS", HAND_THETA, rel_sim_fn, max_expanded=budget,
                        mcts_iters=args.mcts_iters, mcts_seed=seed * 1000 + i) for i, q in enumerate(qs)]
        per_seed.append((aggregate(rows), rows))
    accs = [a["accuracy"] for a, _ in per_seed]
    results["MCTS-hand"] = {
        "acc_by_seed": accs,
        "acc_mean": float(np.mean(accs)),
        "acc_std": float(np.std(accs, ddof=1)) if len(accs) > 1 else 0.0,
        "agg_mean": {k: float(np.mean([a[k] for a, _ in per_seed]))
                     for k in ("accuracy", "avg_expanded", "redundant_ratio", "not_found", "avg_time_s")},
        "by_hop_last_seed": by_hop(per_seed[-1][1]),
        "rows_last_seed": slim(per_seed[-1][1]),
    }
    print("%-10s acc=%.3f ± %.3f  exp=%7.1f  冗余=%.2f  未找到=%d  用时/题=%.3fs  分跳数=%s"
          % ("MCTS-hand", results["MCTS-hand"]["acc_mean"], results["MCTS-hand"]["acc_std"],
             * [results["MCTS-hand"]["agg_mean"][k] for k in ("avg_expanded", "redundant_ratio", "not_found", "avg_time_s")],
             {h: round(v["accuracy"], 2) for h, v in results["MCTS-hand"]["by_hop_last_seed"].items()}))

    out_dir = ensure_dir(RESULTS_DIR / "smoke")
    out = out_dir / f"no_llm_{args.dataset}_{args.split}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已写入", out)


if __name__ == "__main__":
    main()
