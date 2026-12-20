"""数据集加载：自建医疗小图谱和 MetaQA 电影图谱，统一返回 (图谱, 问题列表)。

问题记录的字段：
  id, dataset, text（问句）, topic（起点实体）, hops（跳数）, answer_type（可无）,
  gold_rel_path [[关系, 方向], ...], gold_answers（答案列表）, gold_paths（可无）, split
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import numpy as np

from .config import DATA_DIR
from .data_medical import RELATIONS, REL_SYNONYMS, iter_triples
from .features import relation_similarity
from .graph import KnowledgeGraph
from .questions_medical import build_medical_questions


def load_medical(seed: int = 42) -> tuple[KnowledgeGraph, list[dict]]:
    kg = KnowledgeGraph()
    for r, (ht, tt) in RELATIONS.items():
        kg.declare_relation(r, ht, tt)
    for (h, r, t) in iter_triples():
        kg.add_triple(h, r, t)
    kg.finalize()
    kg.build_type_distances()
    questions = build_medical_questions(kg, seed=seed)
    return kg, questions


def medical_rel_sim(text: str) -> dict[str, float]:
    return relation_similarity(text, REL_SYNONYMS, fuzzy=True)


def split(questions: list[dict], name: str) -> list[dict]:
    return [q for q in questions if q["split"] == name]


ORDER_SEED = 20261220


def canonical_order(questions: list[dict], seed: int = ORDER_SEED) -> list[dict]:
    """固定种子的随机顺序。样本文件按行号存，是按问题类型成块排列的，
    取"前 N 个"之前必须先打散，否则子集会全落在同一类问题上。"""
    qs = sorted(questions, key=lambda q: q["id"])
    idx = np.random.default_rng(seed).permutation(len(qs))
    return [qs[i] for i in idx]


def take_stratified(questions: list[dict], n: int) -> list[dict]:
    """按跳数尽量均分，从规范随机顺序里取 n 题。"""
    out: list[dict] = []
    by_hop: dict[int, list[dict]] = {}
    for q in canonical_order(questions):
        by_hop.setdefault(q["hops"], []).append(q)
    hops = sorted(by_hop)
    base, rem = divmod(n, len(hops))
    for i, h in enumerate(hops):
        out.extend(by_hop[h][: base + (1 if i < rem else 0)])
    return out


def load_dataset(name: str) -> tuple[KnowledgeGraph, list[dict], "Callable[[str], dict[str, float]]", str]:
    """按名字载入数据集，返回 (图谱, 问题列表, 关系词面匹配函数, 给大模型看的关系释义)。"""
    if name == "medical":
        kg, questions = load_medical()
        from .llm_glossary import MEDICAL_GLOSSARY
        return kg, questions, medical_rel_sim, MEDICAL_GLOSSARY
    if name == "metaqa":
        from .metaqa import METAQA_GLOSSARY, load_metaqa, metaqa_rel_sim
        kg, questions = load_metaqa()
        return kg, questions, metaqa_rel_sim, METAQA_GLOSSARY
    raise ValueError(f"不认识的数据集：{name}")


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


__all__ = ["DATA_DIR", "Callable", "canonical_order", "ensure_dir", "load_dataset", "load_medical",
           "medical_rel_sim", "split", "take_stratified"]
