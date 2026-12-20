"""生成自建医疗小图谱的问题集，写入 data/medical/，并打印图谱和问题集的统计。

用法：python -I scripts/build_medical.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK：带重音字母的实体名会报错，traceback 的中文路径也会把输出弄乱
    _s.reconfigure(encoding="utf-8")

import json
from collections import Counter

from kgreason.datasets import DATA_DIR, ensure_dir, load_medical


def main() -> None:
    kg, questions = load_medical(seed=42)
    stats = kg.stats()
    by_split = Counter(q["split"] for q in questions)
    by_split_hop = Counter((q["split"], q["hops"]) for q in questions)
    by_tpl = Counter(q["template"] for q in questions)
    out_dir = ensure_dir(DATA_DIR / "medical")
    (out_dir / "questions.json").write_text(
        json.dumps({"seed": 42, "questions": questions}, ensure_ascii=False, indent=1), encoding="utf-8")
    summary = {
        "kg": stats,
        "n_questions": len(questions),
        "by_split": dict(sorted(by_split.items())),
        "by_split_hop": {f"{s}_{h}hop": n for (s, h), n in sorted(by_split_hop.items())},
        "by_template": dict(sorted(by_tpl.items())),
        "n_multi_answer": sum(1 for q in questions if len(q["gold_answers"]) > 1),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("实体 %d，三元组 %d，关系 %d 种" % (stats["n_entities"], stats["n_triples"], stats["n_relations"]))
    print("实体类型：", stats["entities_by_type"])
    print("关系分布：", stats["triples_by_relation"])
    print("类型冲突：", stats["type_conflicts"])
    print("问题 %d 个；按划分 %s" % (len(questions), dict(sorted(by_split.items()))))
    print("按划分和跳数：", summary["by_split_hop"])
    print("多答案问题 %d 个" % summary["n_multi_answer"])
    print("已写入", out_dir)


if __name__ == "__main__":
    main()
