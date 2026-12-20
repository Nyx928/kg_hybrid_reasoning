"""不调用大模型，把 GA、对比检索、小样本校准、混合判断器整条流程走一遍，确认代码能跑通。

结果写到 results/smoke/preflight_<dataset>.json。这不是正式实验（没有大模型参与）。
用法：python -I scripts/preflight_no_api.py [--dataset medical]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK：带重音字母的实体名会报错，traceback 的中文路径也会把输出弄乱
    _s.reconfigure(encoding="utf-8")

import argparse
import json

import numpy as np

from kgreason.calibration import FewShotCalibrator, collect_records
from kgreason.config import RESULTS_DIR
from kgreason.contrastive import ContrastiveRetriever
from kgreason.datasets import ensure_dir, load_medical, medical_rel_sim, split
from kgreason.evaluate import aggregate, run_one
from kgreason.features import HAND_THETA
from kgreason.ga import run_ga
from kgreason.llm_judge import JudgeFactory


def main() -> None:
    ap = argparse.ArgumentParser(description="不调大模型的流程自检")
    ap.add_argument("--dataset", default="medical")
    ap.add_argument("--quick", action="store_true", help="缩小 GA 规模，只验证流程")
    args = ap.parse_args()
    kg, questions = load_medical()
    rel_sim_fn = medical_rel_sim
    train, val, test = (split(questions, s) for s in ("train", "val", "test"))

    # 1) GA 在 val 上优化先验权重
    ga_kw = dict(pop_size=4, generations=3) if args.quick else {}
    ga = run_ga(kg, val, rel_sim_fn, **ga_kw)
    print("GA：手工 fit=%.2f -> 最优 fit=%.2f；θ=%s" % (ga["hand_fitness"], ga["best_fitness"],
                                                       {k: round(v, 3) for k, v in ga["theta"].items() if k in ga["dims"]}))

    # 2) 对比检索的案例库（只用 train）
    retriever = ContrastiveRetriever(kg, list(kg.relations), rel_sim_fn)
    info = retriever.collect(train, ga["theta"])
    print("对比检索案例库：", info)

    # 3) 用检索器（没有大模型分数）走一遍校准和混合判断器
    factory = JudgeFactory(None, glossary="", retriever=retriever, dry_run=True)
    records = collect_records(kg, train[:20], ga["theta"], rel_sim_fn, factory)
    cal = FewShotCalibrator()
    cal_info = cal.fit(records, n_questions=20)
    print("校准器（无大模型分数时的自检）：", {k: cal_info[k] for k in ("n_records", "n_questions", "pos_rate", "n_with_ct", "w_ct", "loss_before", "loss_after")})
    theta_hybrid = dict(ga["theta"], llm=cal.w_llm, contrast=cal.w_ct)

    rows = [run_one(kg, q, "A*", theta_hybrid, rel_sim_fn, factory) for q in test]
    agg = aggregate(rows)
    print("混合（只有检索证据，没有大模型）在 test 上：acc=%.3f exp=%.1f 判断统计=%s"
          % (agg["accuracy"], agg["avg_expanded"], agg.get("judge")))
    # MCTS 路径也走一下（模拟阶段只查缓存）
    rows_m = [run_one(kg, q, "MCTS", theta_hybrid, rel_sim_fn, factory, mcts_iters=30, mcts_seed=i) for i, q in enumerate(test[:10])]
    print("MCTS 路径自检：", aggregate(rows_m)["accuracy"])

    out = ensure_dir(RESULTS_DIR / "smoke") / f"preflight_{args.dataset}.json"
    out.write_text(json.dumps({"ga": ga, "retriever": retriever.info, "calibrator": cal_info,
                               "hybrid_no_llm": agg, "theta_hybrid": theta_hybrid}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print("已写入", out)


if __name__ == "__main__":
    main()
