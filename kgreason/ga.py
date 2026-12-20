"""遗传算法：在验证集上优化启发函数里不依赖大模型的那几维权重。

染色体   实数向量，每个分量对应一个先验特征的权重，取值限制在 THETA_BOUNDS 内
适应度   fit = 100 × 验证集准确率 − 0.15 × 平均扩展节点数 − 30 × 未找到比例
         （用 A* 在验证集上跑，不接大模型，所以这一步不花接口费用）
算子     保留 2 个精英 + 锦标赛选择（k=3）+ 均匀交叉 + 高斯变异
初始化   1 个手工权重的扰动版，其余在区间内随机
"""
from __future__ import annotations

import numpy as np

from .features import HAND_THETA, THETA_BOUNDS
from .evaluate import run_one


def _theta_from(ind: np.ndarray, dims: list[str], base: dict[str, float]) -> dict[str, float]:
    theta = dict(base)
    theta["llm"] = 0.0
    theta["contrast"] = 0.0
    for k, v in zip(dims, ind):
        theta[k] = float(v)
    return theta


def fitness(ind: np.ndarray, kg, questions: list[dict], rel_sim_fn, dims: list[str],
            base: dict[str, float], budget: int) -> tuple[float, dict]:
    theta = _theta_from(ind, dims, base)
    acc = exp = miss = 0.0
    for q in questions:
        row = run_one(kg, q, "A*", theta, rel_sim_fn, max_expanded=budget)
        acc += 1.0 if row["correct"] else 0.0
        exp += row["expanded"]
        miss += 0.0 if row["found"] else 1.0
    n = len(questions)
    fit = acc * 100.0 / n - exp * 0.15 / n - miss * 30.0 / n
    return fit, {"accuracy": acc / n, "avg_expanded": exp / n, "not_found_ratio": miss / n}


def run_ga(kg, val_questions: list[dict], rel_sim_fn, *, dims: list[str] | None = None,
           pop_size: int = 12, generations: int = 12, seed: int = 7, budget: int = 600) -> dict:
    if dims is None:
        dims = [d for d in ("rel_sim", "dist", "mention", "hub", "reverse", "repeat")
                if d != "dist" or val_questions[0].get("answer_type") is not None]
    lo = np.array([THETA_BOUNDS[d][0] for d in dims])
    hi = np.array([THETA_BOUNDS[d][1] for d in dims])
    base = dict(HAND_THETA)
    rng = np.random.default_rng(seed)

    def evaluate(pop: np.ndarray) -> list[tuple[float, dict]]:
        return [fitness(ind, kg, val_questions, rel_sim_fn, dims, base, budget) for ind in pop]

    def clip(v: np.ndarray) -> np.ndarray:
        return np.minimum(hi, np.maximum(lo, v))

    hand_fit, hand_info = fitness(np.array([HAND_THETA[d] for d in dims]), kg, val_questions, rel_sim_fn, dims, base, budget)

    pop = [clip(np.array([HAND_THETA[d] for d in dims]) + rng.normal(0.0, 0.2, len(dims)))]
    while len(pop) < pop_size:
        pop.append(rng.uniform(lo, hi))
    pop = np.array(pop)

    history = []
    best_ind, best_fit, best_info = None, -float("inf"), None
    for gen in range(generations):
        evaluated = evaluate(pop)
        fits = np.array([f for f, _ in evaluated])
        order = np.argsort(-fits, kind="stable")
        if fits[order[0]] > best_fit:
            best_fit, best_ind, best_info = float(fits[order[0]]), pop[order[0]].copy(), evaluated[order[0]][1]
        history.append({
            "gen": gen, "best": float(fits[order[0]]), "mean": float(fits.mean()),
            "theta": {k: round(float(v), 4) for k, v in _theta_from(pop[order[0]], dims, base).items()},
            **{"best_" + k: round(float(v), 4) for k, v in evaluated[order[0]][1].items()},
        })
        new_pop = [pop[order[0]], pop[order[1]]]                    # 精英
        while len(new_pop) < pop_size:
            def tournament() -> np.ndarray:
                idx = rng.integers(0, pop_size, 3)
                return pop[idx[np.argmax(fits[idx])]]
            p1, p2 = tournament(), tournament()
            child = np.where(rng.random(len(dims)) < 0.5, p1, p2)   # 均匀交叉
            mutate = rng.random(len(dims)) < 0.35                   # 高斯变异
            child = child + mutate * rng.normal(0.0, 0.15, len(dims))
            new_pop.append(clip(child))
        pop = np.array(new_pop)

    return {
        "dims": dims, "pop_size": pop_size, "generations": generations, "seed": seed, "budget": budget,
        "n_val": len(val_questions),
        "hand_theta": {d: HAND_THETA[d] for d in dims}, "hand_fitness": hand_fit, "hand_info": hand_info,
        "theta": _theta_from(best_ind, dims, base), "best_fitness": best_fit, "best_info": best_info,
        "history": history,
    }
