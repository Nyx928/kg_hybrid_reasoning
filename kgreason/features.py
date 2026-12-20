"""启发函数：状态价值 V(n) = θ · f(n)，A* 型搜索用 f(n) = g(n) − V(n) 做优先级。

特征只依赖图谱、问句和搜索过程本身，不看金标答案：
  rel_sim    上一步所走关系与问句的词面匹配度（0-1）
  dist       当前实体到"答案类型"最近节点的图距离 / 8；问题没给答案类型时恒为 0
  mention    当前实体名出现在问句里
  hub        1 / (1 + ln(1 + 度数))，越大说明越不是枢纽节点
  reverse    上一步走的是反向边
  repeat     上一步的关系在路径更早处出现过
  llm        大模型对这一步的语义评分减 0.5（范围 -0.5 到 0.5），没有判断时取 0
  contrast   对比检索给出的支持度减 0.5，没有证据时取 0
两个语义特征都做了中心化，没有信息的节点不会被整体抬高或压低。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .graph import Action, KnowledgeGraph
from .questions_medical import longest_entity_match

PRIOR_FEATS = ["rel_sim", "dist", "mention", "hub", "reverse", "repeat"]
SEM_FEATS = ["llm", "contrast"]
FEATS = PRIOR_FEATS + SEM_FEATS

# 手工启发：靠"答案类型图距离 + 关系词匹配"主导，其余做小修正
HAND_THETA: dict[str, float] = {
    "rel_sim": 0.8, "dist": -1.0, "mention": 0.6, "hub": 0.4,
    "reverse": -0.4, "repeat": -0.9, "llm": 0.0, "contrast": 0.0,
}

# GA 可以搜索的权重区间（只针对不依赖大模型的特征）
THETA_BOUNDS: dict[str, tuple[float, float]] = {
    "rel_sim": (0.0, 1.6), "dist": (-1.8, -0.2), "mention": (0.0, 1.2),
    "hub": (0.0, 1.0), "reverse": (-1.2, 0.0), "repeat": (-1.6, 0.0),
}

# "A*+LLM" 这类未经校准的系统里，大模型评分进入价值函数的权重
LLM_WEIGHT_UNCALIBRATED = 1.5

MAX_DIST = 8


@dataclass
class Verdict:
    """对一个候选动作组 (关系, 方向) 的判断结果。"""
    legal: bool = True
    score: float = 0.5          # 大模型语义分（0-1）
    has_llm: bool = False
    contrast: float = 0.5       # 对比检索支持度（0-1）
    has_contrast: bool = False
    flagged: bool = False       # 大模型判断与检索证据冲突，标为疑似幻觉
    rescued: bool = False       # 大模型否定、但证据支持而保留下来
    source: str = "none"        # none / llm / cache / peek / filtered
    raw_legal: bool | None = None   # 大模型的原始判断（未经证据交叉核对和噪声扰动）
    raw_score: float | None = None


def relation_similarity(text: str, keywords: dict[str, list[str]], fuzzy: bool = False) -> dict[str, float]:
    """每种关系与问句的词面匹配度：问句命中某条关键词 -> 1.0。
    关键词以 "re:" 开头时按正则在转成小写的问句上匹配，否则按子串匹配；
    fuzzy=True 时（中文）不命中的再按 bigram 重叠率打折，否则不匹配就是 0。"""
    lower = text.lower()
    tb = set(text[i:i + 2] for i in range(len(text) - 1)) if fuzzy else set()
    out: dict[str, float] = {}
    for rel, kws in keywords.items():
        best = 0.0
        for kw in kws:
            hit = bool(re.search(kw[3:], lower)) if kw.startswith("re:") else kw.lower() in lower
            if hit:
                best = 1.0
                break
        if best == 0.0 and fuzzy:
            for kw in kws:
                kb = set(kw[i:i + 2] for i in range(len(kw) - 1))
                if kb:
                    best = max(best, 0.35 * len(kb & tb) / len(kb))
        out[rel] = best
    return out


class QuestionContext:
    """一个问题的搜索上下文：问句理解结果 + 特征计算 + 价值函数。"""

    def __init__(self, kg: KnowledgeGraph, question: dict, theta: dict[str, float] | None = None,
                 rel_sim: dict[str, float] | None = None) -> None:
        self.kg = kg
        self.q = question
        self.id = question["id"]
        self.text = question["text"]
        self.topic = question["topic"]
        self.hops = int(question["hops"])
        self.answer_type = question.get("answer_type")
        self.path_rule = question.get("path_rule", "simple")   # simple / no_return
        self.theta = dict(theta) if theta is not None else dict(HAND_THETA)
        self.rel_sim = rel_sim if rel_sim is not None else {}
        self.mentioned = set(longest_entity_match(kg, self.text)) if len(kg.entity_type) <= 2000 else set()
        self._feat_cache: dict[tuple, dict[str, float]] = {}

    def set_theta(self, theta: dict[str, float]) -> None:
        self.theta = dict(theta)

    def is_goal(self, entity: str, depth: int) -> bool:
        if depth != self.hops:
            return False
        if self.answer_type is None:
            return True
        return self.kg.type_of(entity) == self.answer_type

    def features(self, state, action: Action, verdict: Verdict | None) -> dict[str, float]:
        v = verdict or Verdict()
        key = (state.entity, state.depth, action, v.has_llm, v.score, v.has_contrast, v.contrast)
        f = self._feat_cache.get(key)
        if f is not None:
            return f
        other = action.other
        f = {
            "rel_sim": self.rel_sim.get(action.rel, 0.0),
            "dist": (min(self.kg.dist_to_type(other, self.answer_type), MAX_DIST) / MAX_DIST)
            if self.answer_type else 0.0,
            "mention": 1.0 if other in self.mentioned else 0.0,
            "hub": 1.0 / (1.0 + math.log(1.0 + self.kg.degree(other))),
            "reverse": 1.0 if action.direction == "-" else 0.0,
            "repeat": 1.0 if action.rel in {r for (r, _d) in state.steps} else 0.0,
            "llm": (v.score - 0.5) if v.has_llm else 0.0,
            "contrast": (v.contrast - 0.5) if v.has_contrast else 0.0,
        }
        self._feat_cache[key] = f
        return f

    def value(self, state, action: Action, verdict: Verdict | None) -> float:
        f = self.features(state, action, verdict)
        return sum(self.theta.get(k, 0.0) * f[k] for k in FEATS)
