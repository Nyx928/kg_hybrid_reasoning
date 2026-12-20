"""预览大模型判断器的提示词（不发请求、不花钱），并估算 token 用量。

用法：python -I scripts/preview_prompts.py --dataset medical|metaqa [--split test] [--n 3]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK：带重音字母的实体名会报错，traceback 的中文路径也会把输出弄乱
    _s.reconfigure(encoding="utf-8")

import argparse
import re

from kgreason.datasets import load_dataset, split
from kgreason.evaluate import run_one
from kgreason.features import HAND_THETA, LLM_WEIGHT_UNCALIBRATED
from kgreason.llm_judge import JudgeFactory


def est_tokens(s: str) -> int:
    """粗略估算：一个汉字约 1 个 token，其余字符约 4 个字符 1 个 token。"""
    cjk = len(re.findall(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]", s))
    return cjk + (len(s) - cjk) // 4


def main() -> None:
    ap = argparse.ArgumentParser(description="预览判断器提示词（不调用接口）")
    ap.add_argument("--dataset", default="medical")
    ap.add_argument("--split", default="test")
    ap.add_argument("--n", type=int, default=3, help="预览几道题（按跳数轮流取）")
    ap.add_argument("--show-all", action="store_true", help="打印全部提示词，而不是每题前 3 条")
    args = ap.parse_args()

    kg, questions, rel_sim_fn, glossary = load_dataset(args.dataset)
    qs_all = split(questions, args.split)
    hops = sorted({q["hops"] for q in qs_all})
    qs = []
    while len(qs) < args.n:
        for h in hops:
            cand = [q for q in qs_all if q["hops"] == h and q not in qs]
            if cand and len(qs) < args.n:
                qs.append(cand[0])
    theta = dict(HAND_THETA, llm=LLM_WEIGHT_UNCALIBRATED)
    factory = JudgeFactory(None, glossary=glossary, dry_run=True)
    n_req = 0
    user_tokens = []
    for q in qs:
        factory.dry_run_prompts.clear()
        row = run_one(kg, q, "A*", theta, rel_sim_fn, factory, max_expanded=600)
        prompts = list(factory.dry_run_prompts)
        n_req += len(prompts)
        user_tokens.extend(est_tokens(m[1]["content"]) for m in prompts)
        print("=" * 100)
        print(f"题目 {q['id']}  {q['hops']} 跳  判断请求 {len(prompts)} 条  答案 {'对' if row['correct'] else '错'}  扩展 {row['expanded']}")
        print(f"问句：{q['text']}")
        for i, msgs in enumerate(prompts):
            if i >= 3 and not args.show_all:
                print(f"  …… 其余 {len(prompts) - 3} 条略（--show-all 可看）")
                break
            if i == 0 and q is qs[0]:
                print("-" * 40 + " system（所有请求相同，在最前面）" + "-" * 40)
                print(msgs[0]["content"])
                print(f"[system 部分约 {est_tokens(msgs[0]['content'])} tokens]")
            print("-" * 40 + f" user  第 {i + 1} 条  约 {est_tokens(msgs[1]['content'])} tokens" + "-" * 40)
            print(msgs[1]["content"])
    if user_tokens:
        print("=" * 100)
        print(f"共 {len(qs)} 题、{n_req} 条请求、平均每题 {n_req / len(qs):.1f} 条；user 部分平均 {np_mean(user_tokens):.0f} tokens，"
              f"最长 {max(user_tokens)}")


def np_mean(xs):
    return sum(xs) / len(xs)


if __name__ == "__main__":
    main()
