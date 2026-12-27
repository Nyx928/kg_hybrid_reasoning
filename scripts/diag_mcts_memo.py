"""诊断：MCTS 展开树节点时，有多少节点的判断是"模拟阶段只查缓存、没有查到，展开时重新问大模型"得到的。

修复之前（提交 6f26a4b 之前），这些节点会沿用模拟阶段留下的空记录、不再问大模型；修复之后它们会在展开时重新判断。
脚本在干跑模式下（不发请求）统计这些节点占全部展开节点的比例，结果写到 results/full/mcts_memo_diagnostic.json。
修复前第一次估算时把"模拟阶段到过的状态"全部算成受影响，没有区分其中候选组不多于一个、本来就不会发请求的节点，
得到的比例偏大（医疗 11.8% / 28.4%，MetaQA 4.9% / 6.9%）；这个脚本给出的是准确的数。
用法：python -I scripts/diag_mcts_memo.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK
    _s.reconfigure(encoding="utf-8")

import hashlib
import json
from collections import Counter

from kgreason.config import RESULTS_DIR
from kgreason.contrastive import ContrastiveRetriever
from kgreason.datasets import load_dataset, split
from kgreason.evaluate import run_one
from kgreason.features import LLM_WEIGHT_UNCALIBRATED
from kgreason.llm_judge import JudgeFactory, QuestionJudge

FULL = RESULTS_DIR / "full"
BUDGET = {"medical": 3000, "metaqa": 1000}
stats: Counter = Counter()

orig_judge = QuestionJudge.judge


def judge(self, state, groups, allow_api):
    """包一层：展开（allow_api=True）时，如果这个状态在判断器里的记录来自模拟阶段的缓存未命中，就计一次。"""
    hit = self.memo.get((state.ents, state.steps))
    if allow_api and hit is not None:
        if hit[1]:
            stats["expand_hit_complete"] += 1
        else:
            stats["expand_hit_incomplete"] += 1
            stats["expand_hit_incomplete_multi"] += len(groups) >= 2
            stats["incomplete_by_depth_%d" % state.depth] += 1
    elif allow_api:
        stats["expand_fresh"] += 1
        stats["expand_fresh_multi"] += len(groups) >= 2
    else:
        stats["sim_calls"] += 1
    return orig_judge(self, state, groups, allow_api)


QuestionJudge.judge = judge


def seed_of(qid: str) -> int:
    return int(hashlib.sha256(qid.encode("utf-8")).hexdigest()[:8], 16) % (2 ** 31)


out: dict = {"note": "干跑模式（不发请求）。expand_hit_incomplete 是模拟阶段缓存未命中、展开时重新判断的节点数，"
                     "也就是修复前会沿用空记录、不再问大模型的节点数；ratio 是它占全部展开节点的比例。",
             "datasets": {}}
for ds in ("medical", "metaqa"):
    kg, questions, rel_sim_fn, glossary = load_dataset(ds)
    train, _val, test = (split(questions, s) for s in ("train", "val", "test"))
    theta_ga = dict(json.loads((FULL / ds / "ga.json").read_text(encoding="utf-8"))["theta"])
    ret = ContrastiveRetriever(kg, list(kg.relations), rel_sim_fn)
    ret.collect(train, theta_ga, max_expanded=600)
    out["datasets"][ds] = {}
    for name, retriever, theta in (
        ("MCTS-GA+LLM", None, dict(theta_ga, llm=LLM_WEIGHT_UNCALIBRATED, contrast=0.0)),
        ("MCTS-Hybrid", ret, dict(theta_ga, llm=0.0, contrast=0.0)),
    ):
        stats.clear()
        factory = JudgeFactory(None, glossary=glossary, retriever=retriever, dry_run=True)
        for q in test:
            run_one(kg, q, "MCTS", theta, rel_sim_fn, factory, max_expanded=BUDGET[ds], mcts_iters=100,
                    mcts_seed=seed_of(q["id"]))
        inc = stats["expand_hit_incomplete"]
        total = inc + stats["expand_fresh"] + stats["expand_hit_complete"]
        out["datasets"][ds][name] = {
            "expanded_nodes": total, "rejudged_at_expansion": inc, "rejudged_with_multiple_groups": stats["expand_hit_incomplete_multi"],
            "ratio": round(inc / total, 4) if total else None,
            "by_depth": {k.split("_")[-1]: v for k, v in stats.items() if k.startswith("incomplete_by_depth_")},
            "requests_before_fix": stats["expand_fresh_multi"], "requests_after_fix": stats["expand_fresh_multi"] + stats["expand_hit_incomplete_multi"],
        }
        r = out["datasets"][ds][name]
        print(f"{ds:8s} {name:12s} 展开节点 {total}，展开时重新判断 {inc}（候选组>=2 的 {stats['expand_hit_incomplete_multi']}），"
              f"占 {r['ratio']:.1%}；按深度 {r['by_depth']}；干跑请求数 {r['requests_before_fix']} -> {r['requests_after_fix']}")

path = FULL / "mcts_memo_diagnostic.json"
path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("已写入", path)
