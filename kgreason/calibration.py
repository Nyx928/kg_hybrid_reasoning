"""小样本特征校准：用少量带标注的问题，校准语义特征的取值，并估计它们相对符号先验的权重。

两步：
  均值校准  大模型对正例和负例的打分常常挤在高位（比如都在 70 以上）。用校准集里正例、负例的
            平均分把分数拉开：s* = clip((s − μ_neg) / (μ_pos − μ_neg), 0, 1)。
            样本少时两个均值向默认值收缩（每个默认值相当于 pseudo 个虚拟样本）。
  融合权重  V = V_prior + w_llm (s* − 0.5) + w_ct (c − 0.5)。两个 w 用逻辑回归拟合，罚项系数是
            κ / 标注问题数：标注问题越少，w 越靠近 0，也就是越偏向符号先验。

训练记录来自校准问题上 A* 搜索展开的节点：每个（已走路径, 候选组）一条，记先验价值、大模型分数、
检索支持度、这个组在不在金标路径上。
"""
from __future__ import annotations

import numpy as np

from .evaluate import gold_group_keys
from .features import PRIOR_FEATS, QuestionContext, Verdict
from .graph import Action
from .search import Searcher, astar

DEFAULT_MU_POS = 0.9
DEFAULT_MU_NEG = 0.3


def collect_records(kg, questions: list[dict], theta_prior: dict[str, float], rel_sim_fn, judge_factory,
                    max_expanded: int = 600) -> list[dict]:
    """在校准问题上跑 A*（大模型只给分不剪枝），每个（已走路径, 候选组）记一条训练记录。

    一个候选组是"从当前实体沿某个 (关系, 方向) 能走到的全部实体"，大模型分数、检索支持度和金标标签
    都是按组给的，所以记录也按组记，不按边记（按边记会让成员多的大组被重复计权）。
      v_prior   这一组各对端实体的先验价值的平均值
      members   各对端实体（按图谱邻接表的顺序），v_members 是对应的先验价值；
                以后想按边拟合，用这两项就行，不用重新采集
      s_llm     大模型原始分数，没有问到时为 None；s_ct 检索支持度，没有证据时为 None
      label     这个组在不在金标路径上
    """
    records: list[dict] = []
    for q in questions:
        gold = gold_group_keys(q, kg)
        ctx = QuestionContext(kg, q, theta_prior, rel_sim=rel_sim_fn(q["text"]))
        made = judge_factory(q) if judge_factory is not None else None
        inner = getattr(made, "judge", made)           # 工厂返回 QuestionJudge 时用它的 judge 方法，返回函数时直接用
        recs: dict[tuple, dict] = {}

        def judge(state, groups: dict, allow_api: bool, ctx=ctx, gold=gold, recs=recs, q=q):
            verdicts = inner(state, groups, allow_api) if inner is not None else {g: Verdict() for g in groups}
            if allow_api:                                  # 只记展开节点时做的判断，模拟阶段查缓存的不记
                for g, others in groups.items():
                    v = verdicts.get(g, Verdict())
                    v_members = [
                        float(sum(theta_prior.get(k, 0.0) * f[k] for k in PRIOR_FEATS))
                        for f in (ctx.features(state, Action(g[0], g[1], o), v) for o in others)
                    ]
                    recs[(state.ents, state.steps, g)] = {
                        "qid": q["id"],
                        "path": list(state.ents), "steps": [list(x) for x in state.steps], "group": list(g),
                        "members": list(others), "v_members": v_members,
                        "v_prior": sum(v_members) / len(v_members),
                        "s_llm": v.raw_score if v.has_llm else None,
                        "s_ct": v.contrast if v.has_contrast else None,
                        "label": 1 if (state.entity, g[0], g[1]) in gold else 0,
                    }
            return verdicts

        astar(Searcher(ctx, judge, max_expanded=max_expanded))
        records.extend(recs.values())
    return records


class FewShotCalibrator:
    def __init__(self, *, kappa: float = 20.0, pseudo: float = 10.0, lr: float = 0.2, epochs: int = 3000) -> None:
        self.kappa = kappa
        self.pseudo = pseudo
        self.lr = lr
        self.epochs = epochs
        self.mu_pos = DEFAULT_MU_POS
        self.mu_neg = DEFAULT_MU_NEG
        self.w_llm = 0.0
        self.w_ct = 0.0
        self.b = 0.0
        self.info: dict = {}

    def calibrate(self, s: float) -> float:
        span = self.mu_pos - self.mu_neg
        if span < 0.05:
            return max(0.0, min(1.0, s))
        return float(max(0.0, min(1.0, (s - self.mu_neg) / span)))

    def fit(self, records: list[dict], n_questions: int) -> dict:
        """records 的每一项：{"v_prior", "s_llm"（可为 None）, "s_ct"（可为 None）, "label"（0/1）}。"""
        y = np.array([float(r["label"]) for r in records])
        has_llm = np.array([r.get("s_llm") is not None for r in records], dtype=bool)
        has_ct = np.array([r.get("s_ct") is not None for r in records], dtype=bool)
        s_llm = np.array([r["s_llm"] if r.get("s_llm") is not None else DEFAULT_MU_NEG for r in records])
        s_ct = np.array([r["s_ct"] if r.get("s_ct") is not None else 0.5 for r in records])

        # 1) 均值校准
        pos = s_llm[has_llm & (y > 0.5)]
        neg = s_llm[has_llm & (y < 0.5)]
        mu_pos = (pos.sum() + self.pseudo * DEFAULT_MU_POS) / (len(pos) + self.pseudo) if len(pos) else DEFAULT_MU_POS
        mu_neg = (neg.sum() + self.pseudo * DEFAULT_MU_NEG) / (len(neg) + self.pseudo) if len(neg) else DEFAULT_MU_NEG
        self.mu_pos, self.mu_neg = float(mu_pos), float(mu_neg)
        s_star = np.array([self.calibrate(float(v)) if h else 0.5 for v, h in zip(s_llm, has_llm)])

        # 2) 融合权重：先验价值的系数固定为 1，只学两个语义特征的权重和偏置
        Z = np.stack([
            np.array([r["v_prior"] for r in records]),
            np.where(has_llm, s_star - 0.5, 0.0),
            np.where(has_ct, s_ct - 0.5, 0.0),
        ], axis=1)
        w = np.array([0.0, 0.0])
        p0 = float(np.clip(y.mean(), 1e-3, 1 - 1e-3))
        b = float(np.log(p0 / (1 - p0)))
        lam = self.kappa / max(n_questions, 1)

        def loss(wv: np.ndarray, bv: float) -> tuple[float, np.ndarray, float]:
            z = Z[:, 0] + Z[:, 1:] @ wv + bv
            p = 1.0 / (1.0 + np.exp(-z))
            eps = 1e-9
            ce = -(y * np.log(p + eps) + (1 - y) * np.log(1 - p + eps)).mean()
            g = (p - y) / len(y)
            return ce + lam * float(wv @ wv) / 2.0, Z[:, 1:].T @ g + lam * wv, float(g.sum())

        l0, _, _ = loss(w, b)
        for _ in range(self.epochs):
            l, gw, gb = loss(w, b)
            w -= self.lr * gw
            b -= self.lr * gb
        l1, _, _ = loss(w, b)
        self.w_llm, self.w_ct, self.b = float(w[0]), float(w[1]), float(b)
        self.info = {
            "n_records": len(records), "n_questions": n_questions, "pos_rate": float(y.mean()),
            "n_with_llm": int(has_llm.sum()), "n_with_ct": int(has_ct.sum()),
            "mu_pos": self.mu_pos, "mu_neg": self.mu_neg,
            "w_llm": self.w_llm, "w_ct": self.w_ct, "b": self.b,
            "lambda": lam, "loss_before": l0, "loss_after": l1,
        }
        return self.info
