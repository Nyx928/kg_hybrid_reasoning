"""对比式检索增强：从带标注的历史问题里检索相似案例，给候选动作组一个"证据支持度"。

一条案例对应"某类问题、走到某一步、考虑某个候选组"，由两部分表示：
  问句类型  问句对每种关系的词面匹配度（R 维）
  路径结构  候选组的关系 one-hot（R 维）+ 路径里已经用过的关系（R 维）+ 是否逆向（1 维）
            + 当前深度的 one-hot（4 维）
标签：这个候选组在不在金标路径上（在为正例，不在为负例）。
两条案例的相似度 = 问句类型的余弦相似度 × 路径结构的余弦相似度。两者都对得上时相似度才接近 1；
问句换了类型、或者路径前缀不同，相似度会明显掉下来，不会混在一起当证据。
支持度 = 0.5 + 0.5 × Σ w_i (2y_i − 1) / Σ w_i，其中 w_i = sim_i²，只取相似度不低于 min_sim 的前 k 条。
正例把支持度推向 1，负例推向 0，所以叫对比式。可比案例不足 min_cases 条时返回 None，表示没有证据。

案例库只用训练划分的问题建立。
留出模板：两个数据集的问题都由模板生成，同一模板在训练和测试里都会出现，案例库里的"可比案例"实际上接近"按模板查金标
关系链"。score(..., exclude_same_template=True) 打分时排除和当前问题同模板的案例，用来看检索证据对没见过的模板还有没有效；
默认关闭，已有路径的行为不变。
"""
from __future__ import annotations

import numpy as np

from .evaluate import gold_group_keys
from .features import QuestionContext
from .graph import Group
from .search import Searcher, astar


class ContrastiveRetriever:
    def __init__(self, kg, relations: list[str], rel_sim_fn, *, k: int = 20, min_sim: float = 0.85,
                 min_cases: int = 2) -> None:
        self.kg = kg
        self.relations = list(relations)
        self._ridx = {r: i for i, r in enumerate(self.relations)}
        self.rel_sim_fn = rel_sim_fn
        self.k = k
        self.min_sim = min_sim
        self.min_cases = min_cases
        self.sdim = 2 * len(self.relations) + 5
        self._profiles: dict[int, np.ndarray] = {}
        self.P: np.ndarray | None = None    # 问句类型向量，行已归一化
        self.S: np.ndarray | None = None    # 路径结构向量，行已归一化
        self.y: np.ndarray | None = None
        self.qids: list[str] = []
        self.templates: dict[str, str] = {}       # 案例所属问题的模板（问题记录里的 template 字段）
        self._tpl_masks: dict[str, np.ndarray] = {}
        self.info: dict = {}

    # ---------- 向量 ----------

    def _profile(self, question: dict) -> np.ndarray:
        key = id(question)
        p = self._profiles.get(key)
        if p is None:
            sim = self.rel_sim_fn(question["text"])
            p = np.array([sim.get(r, 0.0) for r in self.relations], dtype=np.float32)
            self._profiles[key] = p
        return p

    def vectors(self, question: dict, state, group: Group) -> tuple[np.ndarray, np.ndarray]:
        R = len(self.relations)
        used = {r for (r, _d) in state.steps}
        s = np.zeros(self.sdim, dtype=np.float32)
        if group[0] in self._ridx:
            s[self._ridx[group[0]]] = 1.0
        for r in used:
            if r in self._ridx:
                s[R + self._ridx[r]] = 1.0
        s[2 * R] = 1.0 if group[1] == "-" else 0.0
        s[2 * R + 1 + min(state.depth, 3)] = 1.0
        return self._profile(question), s

    # ---------- 建案例库 ----------

    def collect(self, questions: list[dict], theta: dict[str, float], max_expanded: int = 600) -> dict:
        """在带标注的问题上跑 A*（先验权重，不接大模型），把生成的每个候选组记成一条案例。"""
        profiles, structs, labels, qids = [], [], [], []
        for q in questions:
            gold = gold_group_keys(q, self.kg)
            seen: set[tuple] = set()
            ctx = QuestionContext(self.kg, q, theta, rel_sim=self.rel_sim_fn(q["text"]))
            s = Searcher(ctx, None, max_expanded=max_expanded)

            def on_child(parent, child, action, _verdict, q=q, gold=gold, seen=seen):
                key = (parent.ents, action.group)
                if key in seen:
                    return
                seen.add(key)
                p, st = self.vectors(q, parent, action.group)
                profiles.append(p)
                structs.append(st)
                labels.append(1 if (parent.entity, action.rel, action.direction) in gold else 0)
                qids.append(q["id"])

            astar(s, on_child=on_child)
        P = np.array(profiles, dtype=np.float32) if profiles else np.zeros((0, len(self.relations)), dtype=np.float32)
        S = np.array(structs, dtype=np.float32) if structs else np.zeros((0, self.sdim), dtype=np.float32)
        self.P = _unit(P)
        self.S = _unit(S)
        self.y = np.array(labels, dtype=np.int8)
        self.qids = qids
        self.templates = {q["id"]: q.get("template") for q in questions}
        self._tpl_masks = {}
        self.info = {"n_cases": len(labels), "n_questions": len(questions), "n_relations": len(self.relations),
                     "pos_ratio": float(self.y.mean()) if len(labels) else None,
                     "min_sim": self.min_sim, "k": self.k, "min_cases": self.min_cases,
                     "n_templates": len({t for t in self.templates.values() if t is not None})}
        return self.info

    # ---------- 检索 ----------

    def _sims(self, question: dict, state, group: Group) -> np.ndarray:
        p, s = self.vectors(question, state, group)
        return (_unit(p[None, :])[0] @ self.P.T) * (_unit(s[None, :])[0] @ self.S.T)

    def _template_mask(self, question: dict) -> np.ndarray | None:
        """和当前问题同模板的案例的布尔掩码（True 表示排除）。案例库里没有同模板案例时返回 None。"""
        tpl = question.get("template")
        if tpl is None or not self.qids:
            return None
        mask = self._tpl_masks.get(tpl)
        if mask is None:
            mask = np.array([self.templates.get(q) == tpl for q in self.qids], dtype=bool)
            self._tpl_masks[tpl] = mask
        return mask if mask.any() else None

    def _top(self, sims: np.ndarray) -> np.ndarray:
        k = min(self.k, len(sims))
        top = np.argpartition(-sims, k - 1)[:k]
        top = top[np.argsort(-sims[top], kind="stable")]
        return top[sims[top] >= self.min_sim]

    def score(self, question: dict, state, groups: list[Group],
              exclude_same_template: bool = False) -> dict[Group, float | None]:
        out: dict[Group, float | None] = {g: None for g in groups}
        if self.P is None or len(self.P) == 0:
            return out
        mask = self._template_mask(question) if exclude_same_template else None
        for g in groups:
            sims = self._sims(question, state, g)
            if mask is not None:
                sims = np.where(mask, -1.0, sims)     # 被排除的案例相似度记成负数，过不了 min_sim
            top = self._top(sims)
            if len(top) < self.min_cases:
                continue
            w = sims[top].astype(np.float64) ** 2
            yv = self.y[top].astype(np.float64)
            out[g] = float(0.5 + 0.5 * (w * (2 * yv - 1)).sum() / w.sum())
        return out

    def evidence(self, question: dict, state, group: Group, exclude_same_template: bool = False) -> dict | None:
        """给演示页面用的细节：检索到几条可比案例，几条支持、几条反对。"""
        if self.P is None or len(self.P) == 0:
            return None
        sims = self._sims(question, state, group)
        if exclude_same_template:
            mask = self._template_mask(question)
            if mask is not None:
                sims = np.where(mask, -1.0, sims)
        top = self._top(sims)
        if len(top) < self.min_cases:
            return None
        n_pos = int(self.y[top].sum())
        return {"n_cases": int(len(top)), "n_support": n_pos, "n_against": int(len(top) - n_pos),
                "max_sim": float(sims[top[0]])}


def _unit(M: np.ndarray) -> np.ndarray:
    if len(M) == 0:
        return M
    n = np.linalg.norm(M, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return M / n
