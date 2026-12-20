"""小样本特征校准：用少量带标注的问题，校准语义特征的取值，并估计它们相对符号先验的权重。

两步：
  均值校准  大模型对正例和负例的打分常常挤在高位（比如都在 70 以上）。用校准集里正例、负例的
            平均分把分数拉开：s* = clip((s − μ_neg) / (μ_pos − μ_neg), 0, 1)。
            样本少时两个均值向默认值收缩（每个默认值相当于 pseudo 个虚拟样本）。
  融合权重  V = V_prior + w_llm (s* − 0.5) + w_ct (c − 0.5)。两个 w 用逻辑回归拟合，罚项系数是
            κ / 标注问题数：标注问题越少，w 越靠近 0，也就是越偏向符号先验。

训练记录来自校准问题上 A* 搜索生成的候选组：先验价值、大模型分数、检索支持度、是否在金标路径上。
"""
from __future__ import annotations

import numpy as np

from .evaluate import gold_group_keys
from .features import PRIOR_FEATS, QuestionContext
from .search import Searcher, astar

DEFAULT_MU_POS = 0.9
DEFAULT_MU_NEG = 0.3


def collect_records(kg, questions: list[dict], theta_prior: dict[str, float], rel_sim_fn, judge_factory,
                    max_expanded: int = 600) -> list[dict]:
    """在校准问题上跑 A*（大模型只给分不剪枝），把生成的每个候选组记成一条训练记录：
    先验价值、大模型原始分数、检索支持度、这个组在不在金标路径上。"""
    records: list[dict] = []
    for q in questions:
        gold = gold_group_keys(q, kg)
        ctx = QuestionContext(kg, q, theta_prior, rel_sim=rel_sim_fn(q["text"]))
        judge = judge_factory(q) if judge_factory is not None else None
        s = Searcher(ctx, judge.judge if judge is not None else None, max_expanded=max_expanded)

        def on_child(parent, child, action, verdict, q=q, gold=gold):
            f = ctx.features(parent, action, verdict)
            records.append({
                "qid": q["id"],
                "v_prior": float(sum(theta_prior.get(k, 0.0) * f[k] for k in PRIOR_FEATS)),
                "s_llm": verdict.raw_score if verdict.has_llm else None,
                "s_ct": verdict.contrast if verdict.has_contrast else None,
                "label": 1 if (parent.entity, action.rel, action.direction) in gold else 0,
            })

        astar(s, on_child=on_child)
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
