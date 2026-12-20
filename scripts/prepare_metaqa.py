"""MetaQA 的抽样与核对：按跳数和问题类型分层抽样，写入 data/metaqa/samples.json 和 summary.json。

核对三件事：
  行数      每个问答文件、类型文件的行数是否等于官方 README 的数字
  可解析    主题实体和答案是否都能在知识库里找到
  链一致    从主题实体沿类型标签推出的关系链走到底（不回到主题实体），得到的集合是否等于官方答案
            对不上的记下例子（抽查发现是同名电影被合并成一个实体造成的，官方答案是知识库结果的子集）
数据目录是下载来的，按不可信数据处理：这个脚本在项目根目录用 python -I 运行，只读文本。
用法：python -I scripts/prepare_metaqa.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK：带重音字母的实体名会报错，traceback 的中文路径也会把输出弄乱
    _s.reconfigure(encoding="utf-8")

import json
import math
from collections import Counter, defaultdict

import numpy as np

from kgreason.config import DATA_DIR
from kgreason.datasets import ensure_dir
from kgreason.graph import chain_gold_no_return
from kgreason.metaqa import (
    HOPS, RAW_DIR, SAMPLE_SEED, SAMPLE_SIZES, load_metaqa_kg, metaqa_rel_sim, read_split, resolve_questions,
)

OFFICIAL_COUNTS = {("1-hop", "train"): 96106, ("1-hop", "val"): 9992, ("1-hop", "test"): 9947,
                   ("2-hop", "train"): 118980, ("2-hop", "val"): 14872, ("2-hop", "test"): 14872,
                   ("3-hop", "train"): 114196, ("3-hop", "val"): 14274, ("3-hop", "test"): 14274}


def count_lines(path: Path) -> int:
    with open(path, encoding="utf-8") as f:
        return sum(1 for line in f if line.strip())


def stratified_pick(records: list[dict], n: int, rng: np.random.Generator) -> list[int]:
    """按问题类型分层，比例分配（最大余数法），每层内随机抽取。返回选中的行号。"""
    by: dict[str, list[int]] = defaultdict(list)
    for r in records:
        by[r["qtype"]].append(r["line"])
    total = len(records)
    raw = {t: n * len(v) / total for t, v in by.items()}
    quota = {t: min(int(math.floor(x)), len(by[t])) for t, x in raw.items()}
    short = min(n - sum(quota.values()), sum(len(by[t]) - quota[t] for t in by))
    for t in sorted(raw, key=lambda t: -(raw[t] - math.floor(raw[t]))):
        if short <= 0:
            break
        room = len(by[t]) - quota[t]
        take = min(room, 1 + int(short > len(by)))
        quota[t] += take
        short -= take
    picked: list[int] = []
    for t in sorted(by):
        lines = sorted(by[t])
        k = min(quota[t], len(lines))
        idx = rng.choice(len(lines), size=k, replace=False)
        picked.extend(lines[i] for i in idx)
    return sorted(picked)


def main() -> None:
    kg, lower_map = load_metaqa_kg()
    rng = np.random.default_rng(SAMPLE_SEED)
    picked: dict[str, dict[str, list[int]]] = {}
    summary: dict = {
        "kb": kg.stats(), "kb_bad_lines": getattr(kg, "metaqa_bad_lines", 0),
        "official_counts": {f"{h}_{s}": n for (h, s), n in OFFICIAL_COUNTS.items()},
        "line_counts_ok": True, "sample_seed": SAMPLE_SEED, "sample_sizes": SAMPLE_SIZES, "per_hop": {},
    }
    out_questions = []
    for hops in HOPS:
        summary["per_hop"][hops] = {}
        picked[hops] = {}
        for split in ("train", "val", "test"):
            name = "dev" if split == "val" else split
            n_qa = count_lines(RAW_DIR / hops / "vanilla" / f"qa_{name}.txt")
            n_qt = count_lines(RAW_DIR / hops / f"qa_{name}_qtype.txt")
            ok = n_qa == n_qt == OFFICIAL_COUNTS[(hops, split)]
            summary["line_counts_ok"] &= ok
            records = read_split(RAW_DIR, hops, split)
            resolved, dropped = resolve_questions(records, kg, lower_map)
            lines = stratified_pick(resolved, SAMPLE_SIZES[split], rng)
            picked[hops][split] = lines
            sample = [r for r in resolved if r["line"] in set(lines)]

            # 链一致与词表覆盖：在样本上逐题核对（官方答案是"不回到主题实体"的路径的终点集合）
            chain_ok = lex_ok = 0
            level_sizes: dict[int, list[int]] = defaultdict(list)
            mismatches = []
            for q in sample:
                valid, _keys = chain_gold_no_return(kg, q["topic"], [(r, d) for (r, d) in q["gold_rel_path"]])
                for i, s in enumerate(valid):
                    level_sizes[i].append(len(s))
                same = valid[-1] == set(q["gold_answers"])
                chain_ok += same
                if not same and len(mismatches) < 5:
                    mismatches.append({"text": q["text"], "gold": q["gold_answers"], "chain": sorted(valid[-1])})
                sim = metaqa_rel_sim(q["text"])
                lex_ok += all(sim.get(r, 0.0) >= 1.0 for (r, _d) in q["gold_rel_path"])

            # 全量上的链一致率：每格随机抽 300 题
            probe_idx = rng.choice(len(resolved), size=min(300, len(resolved)), replace=False)
            probe_ok = 0
            for i in probe_idx:
                qq = resolved[i]
                probe_ok += chain_gold_no_return(kg, qq["topic"], [(r, d) for (r, d) in qq["gold_rel_path"]])[0][-1] == set(qq["gold_answers"])
            info = {
                "n_file": len(records), "n_resolved": len(resolved), "dropped": dropped,
                "line_counts_ok": ok, "n_sampled": len(sample),
                "n_qtypes_in_sample": len({q["qtype"] for q in sample}),
                "chain_consistent_in_sample": chain_ok, "chain_mismatch_examples": mismatches,
                "lexicon_covers_all_gold_relations": lex_ok,
                "chain_consistency_probe": {"n": len(probe_idx), "ok": probe_ok},
                "gold_level_size_median": {str(d): float(np.median(v)) for d, v in sorted(level_sizes.items())},
                "topic_degree_median": float(np.median([kg.degree(q["topic"]) for q in sample])),
            }
            summary["per_hop"][hops][split] = info
            print(f"{hops} {split:5s} 行数{'一致' if ok else '不一致'}（{n_qa}/{n_qt}） 可解析 {len(resolved)} 抽样 {len(sample)}"
                  f"（{info['n_qtypes_in_sample']} 类） 链一致 {chain_ok}/{len(sample)} 词表覆盖 {lex_ok}/{len(sample)}"
                  f" 全量探针 {probe_ok}/{len(probe_idx)}")
            out_questions.extend(sample)

    out_dir = ensure_dir(DATA_DIR / "metaqa")
    (out_dir / "samples.json").write_text(json.dumps({
        "dataset": "MetaQA", "seed": SAMPLE_SEED, "sizes": SAMPLE_SIZES, "picked": picked,
        "note": "行号从 0 起，按官方 qa_*.txt 文件的行序；val 对应官方的 dev",
    }, ensure_ascii=False), encoding="utf-8")
    summary["n_sampled_total"] = len(out_questions)
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("知识库：", {k: summary["kb"][k] for k in ("n_entities", "n_triples", "n_relations", "type_conflicts")})
    print("实体类型：", summary["kb"]["entities_by_type"])
    print("样本共 %d 题；抽样文件和核对结果已写入 %s" % (len(out_questions), out_dir))
    if not summary["line_counts_ok"]:
        raise SystemExit("有文件的行数和官方 README 对不上")


if __name__ == "__main__":
    main()
