"""评测：跑一个系统、判定对错、汇总指标。

搜索内核不看金标；这里在搜索结束后用金标答案判定对错（Hits@1：返回的实体在答案集合里），
并统计扩展节点里有多少落在金标路径的对齐位置上。
大模型的各项计数都按题单独记录再求和，不做跨题累加。
"""
from __future__ import annotations

from collections import Counter
from typing import Callable

from .features import QuestionContext, Verdict
from .graph import KnowledgeGraph, chain_gold_no_return
from .search import Searcher, astar, bfs, mcts


_GOLD_CACHE: dict[str, tuple[list[set[str]], set[tuple[str, str, str]]]] = {}


def _chain_gold(question: dict, kg: KnowledgeGraph) -> tuple[list[set[str]], set[tuple[str, str, str]]]:
    """没有逐条金标路径的问题（MetaQA）：沿金标关系链按"不回到主题实体"扩展，按问题缓存。"""
    hit = _GOLD_CACHE.get(question["id"])
    if hit is None:
        chain = [(r, d) for (r, d) in question["gold_rel_path"]]
        hit = chain_gold_no_return(kg, question["topic"], chain)
        if len(_GOLD_CACHE) > 4000:
            _GOLD_CACHE.clear()
        _GOLD_CACHE[question["id"]] = hit
    return hit


def gold_positions(question: dict, kg: KnowledgeGraph) -> dict[int, set[str]]:
    """每一跳上出现在金标路径里的实体集合。"""
    if question.get("gold_paths"):
        out: dict[int, set[str]] = {}
        for p in question["gold_paths"]:
            for i, e in enumerate(p):
                out.setdefault(i, set()).add(e)
        return out
    return {i: s for i, s in enumerate(_chain_gold(question, kg)[0])}


def gold_group_keys(question: dict, kg: KnowledgeGraph) -> set[tuple[str, str, str]]:
    """金标路径上的 (起点实体, 关系, 方向)。一个候选组只要有一条边在其中，就算落在金标上。"""
    if question.get("gold_paths"):
        keys = set()
        for p in question["gold_paths"]:
            for i, (r, d) in enumerate(question["gold_rel_path"]):
                keys.add((p[i], r, d))
        return keys
    return _chain_gold(question, kg)[1]


def score_row(row: dict, question: dict, kg: KnowledgeGraph) -> dict:
    row["correct"] = bool(row["found"]) and row["answer"] in set(question["gold_answers"])
    gold_at = gold_positions(question, kg)
    n_exp = len(row["exp_pairs"])
    eff = sum(1 for (d, e) in row["exp_pairs"] if e in gold_at.get(d, ()))
    row["redundant"] = 1.0 - eff / n_exp if n_exp else 1.0
    row["gold_expanded"] = eff
    # 对候选组的判断与金标对照
    gk = gold_group_keys(question, kg)
    st: Counter = Counter()
    for j in row.get("judgments", ()):
        on_gold = (j["entity"], j["rel"], j["dir"]) in gk
        if j["has_llm"]:
            st["llm_groups"] += 1
            raw = j.get("raw_legal")
            if raw is not None:
                st["llm_groups_raw"] += 1
                if raw and on_gold:
                    st["raw_approve_gold"] += 1
                elif raw and not on_gold:
                    st["raw_approve_nongold"] += 1
                elif (not raw) and on_gold:
                    st["raw_deny_gold"] += 1
                else:
                    st["raw_deny_nongold"] += 1
            if (not j["legal"]) and on_gold:
                st["final_deny_gold"] += 1
            if j["legal"] and not on_gold:
                st["final_approve_nongold"] += 1
        if j["flagged"]:
            st["flags"] += 1
            raw_j = j.get("raw_legal")
            if raw_j is not None and raw_j != on_gold:
                st["flags_true"] += 1
        if j["rescued"]:
            st["rescued"] += 1
            if on_gold:
                st["rescued_true"] += 1
        if j["source"] == "filtered":
            st["filtered_groups"] += 1
            if on_gold:
                st["filtered_gold"] += 1
    row["judge_stats"] = dict(st)
    return row


def aggregate(rows: list[dict]) -> dict:
    n = len(rows)
    answered = [r for r in rows if r["found"]]
    out = {
        "n": n,
        "accuracy": sum(1.0 for r in rows if r["correct"]) / n if n else 0.0,
        "avg_expanded": sum(r["expanded"] for r in rows) / n if n else 0.0,
        "avg_steps": (sum(len(r["path"]) for r in answered) / len(answered)) if answered else 0.0,
        "redundant_ratio": sum(r["redundant"] for r in rows) / n if n else 0.0,
        "not_found": sum(1 for r in rows if not r["found"]),
        "avg_time_s": sum(r["time_s"] for r in rows) / n if n else 0.0,
    }
    keys = ("llm_groups", "llm_groups_raw", "raw_approve_gold", "raw_approve_nongold", "raw_deny_gold",
            "raw_deny_nongold", "final_deny_gold", "final_approve_nongold", "flags", "flags_true",
            "rescued", "rescued_true", "filtered_groups", "filtered_gold")
    tot: Counter = Counter()
    for r in rows:
        tot.update(r.get("judge_stats", {}))
    if tot["llm_groups"]:
        out["judge"] = {k: tot[k] for k in keys if tot[k]}
        out["judge"]["raw_deny_gold_rate"] = tot["raw_deny_gold"] / tot["llm_groups_raw"] if tot["llm_groups_raw"] else None
        out["judge"]["raw_approve_nongold_rate"] = tot["raw_approve_nongold"] / tot["llm_groups_raw"] if tot["llm_groups_raw"] else None
    usage: Counter = Counter()
    for r in rows:
        usage.update(r.get("llm_usage", {}))
    if usage:
        out["llm_usage"] = dict(usage)
        if usage.get("api_calls") or usage.get("cache_hits"):
            out["llm_usage"]["calls_per_question"] = (usage.get("api_calls", 0) + usage.get("cache_hits", 0)) / n
    return out


def run_one(
    kg: KnowledgeGraph,
    question: dict,
    system: str,
    theta: dict[str, float] | None = None,
    rel_sim_fn: Callable[[str], dict[str, float]] | None = None,
    judge_factory: Callable[[dict], object] | None = None,
    *,
    max_expanded: int = 3000,
    mcts_iters: int = 100,
    mcts_seed: int = 0,
    capture_tree: bool = False,
) -> dict:
    ctx = QuestionContext(kg, question, theta, rel_sim=rel_sim_fn(question["text"]) if rel_sim_fn else None)
    judge = judge_factory(question) if judge_factory is not None else None
    s = Searcher(ctx, judge.judge if judge is not None else None, max_expanded=max_expanded, capture_tree=capture_tree)
    if system == "BFS":
        row = bfs(s)
    elif system == "A*":
        row = astar(s)
    elif system == "MCTS":
        row = mcts(s, iterations=mcts_iters, seed=mcts_seed)
    else:
        raise ValueError(system)
    score_row(row, question, kg)
    if judge is not None and hasattr(judge, "counters"):
        row["llm_usage"] = dict(judge.counters)
    return row
