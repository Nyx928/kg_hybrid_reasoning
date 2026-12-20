"""自建医疗小图谱上的多跳问题：模板实例化 + 划分（2~4 跳）。

每个问题带有起点实体、跳数、答案类型、金标关系链和全部金标实体路径。
金标信息只在评测和训练校准模块时使用，搜索过程本身不接触。
"""
from __future__ import annotations

import numpy as np

from .data_medical import REL_SYNONYMS
from .graph import KnowledgeGraph, iter_paths

# 模板：(编号, 起点类型, 金标关系链 [(关系, 方向)], 答案类型, 问句写法列表)
# 方向：'+' 沿关系头->尾，'-' 沿尾->头。起点的类型决定合法方向。
TEMPLATES = [
    ("T2a", "疾病", [("一线药物", "+"), ("副作用", "+")], "症状", [
        "服用治疗{e0}的一线药物后，可能出现哪些不良反应？",
        "{e0}患者常用的一线药物会引起什么副作用？"]),
    ("T2b", "疾病", [("并发", "+"), ("所属科室", "+")], "科室", [
        "{e0}患者可能并发的疾病，一般应该挂哪个科？",
        "得了{e0}之后可能继发的疾病，应该去哪个科就诊？"]),
    ("T2c", "疾病", [("一线药物", "+"), ("用药禁忌", "+")], "疾病", [
        "{e0}的一线药物对哪种疾病禁用？",
        "医生给{e0}开的一线药物，不能用在哪类疾病患者身上？"]),
    ("T2d", "疾病", [("一线药物", "+"), ("可用于治疗", "+")], "疾病", [
        "{e0}的一线药物还可以用来治疗哪些疾病？",
        "除了{e0}本身，{e0}的常用药物还能治疗哪些疾病？"]),
    ("T2e", "疾病", [("典型检查", "+"), ("检查归属科室", "+")], "科室", [
        "{e0}的典型检查一般在哪个科室做？",
        "给{e0}患者开的典型检查，通常在哪个科做？"]),
    ("T2f", "症状", [("典型症状", "-"), ("一线药物", "+")], "药物", [
        "{e0}是哪种疾病的典型症状？这种疾病常用的一线药物是什么？",
        "{e0}是哪种疾病的典型症状？这种疾病的首选药是什么？"]),
    ("T2g", "疾病", [("并发", "+"), ("典型症状", "+")], "症状", [
        "{e0}可能并发的疾病有哪些典型症状？"]),
    # ---- 3 跳 ----
    ("T3a", "疾病", [("并发", "+"), ("一线药物", "+"), ("副作用", "+")], "症状", [
        "{e0}患者可能并发的疾病，常用的一线药物会引起什么不良反应？"]),
    ("T3b", "疾病", [("并发", "+"), ("典型检查", "+"), ("检查归属科室", "+")], "科室", [
        "{e0}可能并发的疾病，其典型检查在哪个科室做？"]),
    ("T3c", "症状", [("典型症状", "-"), ("并发", "+"), ("所属科室", "+")], "科室", [
        "{e0}是哪种疾病的典型症状？这种疾病可能继发的疾病应该挂哪个科？"]),
    ("T3d", "症状", [("典型症状", "-"), ("一线药物", "+"), ("可用于治疗", "+")], "疾病", [
        "{e0}是哪种疾病的典型症状？这种疾病的一线药物还能治疗哪些疾病？"]),
    ("T3e", "疾病", [("并发", "+"), ("一线药物", "+"), ("用药禁忌", "+")], "疾病", [
        "{e0}可能并发的疾病常用的一线药物，对哪种疾病禁用？"]),
    ("T3f", "疾病", [("一线药物", "+"), ("用药禁忌", "+"), ("典型检查", "+")], "检查", [
        "{e0}的一线药物对哪种疾病禁用？被禁用疾病的典型检查是什么？"]),
    # ---- 4 跳 ----
    ("T4a", "症状", [("典型症状", "-"), ("并发", "+"), ("一线药物", "+"), ("副作用", "+")], "症状", [
        "{e0}是哪种疾病的典型症状？这种疾病可能并发的疾病常用的一线药物，会引起什么不良反应？"]),
    ("T4b", "疾病", [("并发", "+"), ("一线药物", "+"), ("用药禁忌", "+"), ("典型检查", "+")], "检查", [
        "{e0}可能并发的疾病常用的一线药物，对哪种疾病禁用？被禁用疾病需要做什么检查？"]),
    ("T4c", "症状", [("典型症状", "-"), ("一线药物", "+"), ("用药禁忌", "+"), ("所属科室", "+")], "科室", [
        "{e0}是哪种疾病的典型症状？这种疾病的一线药物对哪种疾病禁用？被禁用的疾病应该挂哪个科？"]),
    ("T4d", "疾病", [("并发", "+"), ("典型检查", "+"), ("检查归属科室", "+"), ("所属科室", "-")], "疾病", [
        "{e0}可能并发的疾病，其典型检查在哪个科室做？这个科室还负责诊治哪些疾病？"]),
]


def estimate_hops(text: str) -> int:
    """数问句里的关系词组：最长匹配优先，同组只算一次，跨组重叠让位给长词。"""
    matches = []
    for rel, syns in REL_SYNONYMS.items():
        for s in syns:
            start = 0
            while True:
                i = text.find(s, start)
                if i < 0:
                    break
                matches.append((i, i + len(s), rel))
                start = i + 1
    matches.sort(key=lambda m: m[1] - m[0], reverse=True)
    kept, used = [], set()
    for (a, b, rel) in matches:
        if rel in used:
            continue
        if any(not (b <= ka or a >= kb) for (ka, kb, kr) in kept):
            continue
        kept.append((a, b, rel))
        used.add(rel)
    return len(kept)


def longest_entity_match(kg: KnowledgeGraph, text: str) -> list[str]:
    """问句里出现的实体（最长匹配，防止"糖尿病"误匹配"糖尿病视网膜病变"）。"""
    found: list[str] = []
    covered: list[tuple[int, int]] = []
    for n in sorted(kg.entity_type, key=len, reverse=True):
        i = text.find(n)
        if i < 0:
            continue
        j = i + len(n)
        if any(not (j <= a or i >= b) for (a, b) in covered):
            continue
        found.append(n)
        covered.append((i, j))
    return found


def build_medical_questions(kg: KnowledgeGraph, seed: int = 42, cap_per_template: int = 9) -> list[dict]:
    rng = np.random.default_rng(seed)
    questions: list[dict] = []
    for (tid, src_type, rel_path, ans_type, builders) in TEMPLATES:
        cands = []
        for src in kg.entities_of_type(src_type):
            paths = list(iter_paths(kg, src, rel_path))
            if not paths:
                continue
            cands.append((src, paths, sorted({p[-1] for p in paths})))
        order = rng.permutation(len(cands))
        cands = [cands[i] for i in order]
        # 答案唯一的实例排前面，保留少量多答案实例
        cands.sort(key=lambda c: (len(c[2]) != 1, len(c[2])))
        used_variants: dict[str, int] = {}
        n_taken = 0
        for (src, paths, answers) in cands:
            if n_taken >= cap_per_template:
                break
            vi = used_variants.get(src, 0)
            if vi >= len(builders):
                continue
            text = builders[vi].format(e0=src)
            used_variants[src] = vi + 1
            if any(a in text for a in answers):       # 问句里不能出现答案
                continue
            if longest_entity_match(kg, text) != [src]:  # 问句里提到的实体必须恰好是起点
                continue
            if estimate_hops(text) != len(rel_path):
                continue
            questions.append({
                "id": f"medical:{tid}_{src}",
                "dataset": "medical",
                "template": tid,
                "text": text,
                "topic": src,
                "hops": len(rel_path),
                "answer_type": ans_type,
                "gold_rel_path": [[r, d] for (r, d) in rel_path],
                "gold_paths": paths,
                "gold_answers": answers,
                "path_rule": "simple",
            })
            n_taken += 1
    # 去重：同一实例（起点 + 关系链）只留一条
    seen, uniq = set(), []
    for q in questions:
        key = (q["topic"], tuple(map(tuple, q["gold_rel_path"])))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(q)
    # 按模板分层切成 train / val / test，比例约 3 : 2.5 : 4.5
    order = rng.permutation(len(uniq))
    uniq = [uniq[i] for i in order]
    by_tpl: dict[str, list[dict]] = {}
    for q in uniq:
        by_tpl.setdefault(q["template"], []).append(q)
    out = []
    for tpl, qs in sorted(by_tpl.items()):
        n = len(qs)
        n_tr, n_va = int(round(n * 0.30)), int(round(n * 0.25))
        for q in qs[:n_tr]:
            q["split"] = "train"
        for q in qs[n_tr:n_tr + n_va]:
            q["split"] = "val"
        for q in qs[n_tr + n_va:]:
            q["split"] = "test"
        out.extend(qs)
    return out
