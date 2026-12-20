"""三套搜索内核：BFS / A* 型最佳优先 / MCTS，共用同一种状态、动作和结果格式。

状态     (当前实体, 深度, 已走实体序列, 已走 (关系, 方向) 序列)
动作     (关系, 方向, 对端实体)；路径约束由数据集决定（见 Searcher.candidate_groups）
目标     深度等于问题的跳数，且（问题给了答案类型时）实体类型相符
终止     弹出目标 / 队列或堆耗尽 / 扩展预算用完

大模型只在"评估一个节点的候选动作组"时介入：judge(state, groups, allow_api) 给每个
(关系, 方向) 组返回一个 Verdict，不合法的组不生成子节点。BFS 是盲搜，不调用判断器；
MCTS 的模拟阶段只查缓存、不发请求。
这里的代码不读任何金标信息，答对与否在 evaluate.py 里判定。大模型相关的计数按题单独统计。
判断日志（judgments）只记展开节点时做的判断；MCTS 模拟阶段查缓存得到的结果不重复记。
"""
from __future__ import annotations

import heapq
import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

import numpy as np

from .features import QuestionContext, Verdict
from .graph import Action, Group

JudgeFn = Callable[["State", "dict[Group, list[str]]", bool], "dict[Group, Verdict]"]


@dataclass(frozen=True)
class State:
    entity: str
    depth: int
    ents: tuple[str, ...]
    steps: tuple[Group, ...]


def start_state(topic: str) -> State:
    return State(topic, 0, (topic,), ())


def state_key(st: State) -> tuple[str, int, Group | None]:
    return (st.entity, st.depth, st.steps[-1] if st.steps else None)


class Searcher:
    """一次搜索的外部依赖：上下文、判断器、预算，以及评估日志和搜索树的记录。"""

    def __init__(self, ctx: QuestionContext, judge: JudgeFn | None = None, *,
                 max_expanded: int = 3000, capture_tree: bool = False, tree_cap: int = 5000) -> None:
        self.ctx = ctx
        self.judge = judge
        self.max_expanded = max_expanded
        self.judgments: list[dict] = []          # 每个被判断过的候选组一条
        self.tree: list[dict] | None = [] if capture_tree else None
        self._tree_ids: dict[tuple, int] = {}
        self._tree_cap = tree_cap

    def is_goal(self, st: State) -> bool:
        return self.ctx.is_goal(st.entity, st.depth)

    def candidate_groups(self, st: State) -> dict[Group, list[str]]:
        """当前实体的候选动作组。路径约束由数据集决定：simple 表示路径上不重复任何实体，
        no_return 表示只不回到起点实体（MetaQA 官方答案的生成规则）。"""
        banned = st.ents if self.ctx.path_rule == "simple" else st.ents[:1]
        out = {}
        for g, others in self.ctx.kg.neighbor_groups(st.entity).items():
            fresh = [o for o in others if o not in banned]
            if fresh:
                out[g] = fresh
        return out

    def assess(self, st: State, groups: dict[Group, list[str]], allow_api: bool) -> dict[Group, Verdict]:
        if self.judge is None or not groups:
            return {g: Verdict() for g in groups}
        verdicts = self.judge(st, groups, allow_api)
        if not allow_api:
            return verdicts     # 模拟阶段只是查缓存，不算一次新的判断，不记进日志
        for g, v in verdicts.items():
            self.judgments.append({
                "depth": st.depth, "entity": st.entity, "rel": g[0], "dir": g[1],
                "n": len(groups.get(g, ())), "legal": v.legal, "score": round(v.score, 4),
                "has_llm": v.has_llm, "contrast": round(v.contrast, 4), "has_contrast": v.has_contrast,
                "flagged": v.flagged, "rescued": v.rescued, "source": v.source,
                "raw_legal": v.raw_legal,
                "raw_score": None if v.raw_score is None else round(v.raw_score, 4),
            })
        return verdicts

    def children(self, st: State, allow_api: bool = True) -> list[tuple[State, Action, Verdict]]:
        groups = self.candidate_groups(st)
        if not groups:
            return []
        verdicts = self.assess(st, groups, allow_api)
        out = []
        for g, others in groups.items():
            v = verdicts.get(g, Verdict())
            if not v.legal:
                continue
            for o in others:
                out.append((State(o, st.depth + 1, st.ents + (o,), st.steps + (g,)), Action(g[0], g[1], o), v))
        return out

    def value(self, st: State, child: State, action: Action, v: Verdict) -> float:
        return self.ctx.value(st, action, v)

    # ---------- 搜索树记录（可视化用） ----------

    def tree_add(self, key: tuple, parent: tuple | None, st: State, action: Action | None,
                 v: Verdict | None, value: float | None, status: str) -> None:
        if self.tree is None or key in self._tree_ids or len(self.tree) >= self._tree_cap:
            return
        self._tree_ids[key] = len(self.tree)
        self.tree.append({
            "id": len(self.tree),
            "parent": self._tree_ids.get(parent) if parent is not None else None,
            "entity": st.entity, "depth": st.depth,
            "rel": action.rel if action else None, "dir": action.direction if action else None,
            "value": None if value is None else round(value, 4),
            "llm": (round(v.score, 4) if v is not None and v.has_llm else None),
            "flagged": bool(v is not None and v.flagged), "status": status, "visits": 0,
        })

    def tree_set(self, key: tuple, **fields) -> None:
        if self.tree is None or key not in self._tree_ids:
            return
        self.tree[self._tree_ids[key]].update(fields)


def new_result(system: str, ctx: QuestionContext) -> dict:
    return {
        "system": system, "qid": ctx.id, "hops": ctx.hops,
        "found": False, "answer": None, "path": None,
        "expanded": 0, "generated": 0, "exp_pairs": [], "time_s": 0.0,
        "judgments": [], "tree": None,
    }


def _finalize(res: dict, s: Searcher, t0: float) -> dict:
    res["time_s"] = round(time.perf_counter() - t0, 4)
    res["judgments"] = s.judgments
    res["tree"] = s.tree
    return res


def _trace(parent: dict, key: tuple) -> list[list]:
    steps = []
    while parent.get(key) is not None:
        pk, act = parent[key]
        steps.append([act.rel, act.direction, key[0]])
        key = pk
    steps.reverse()
    return steps


def bfs(s: Searcher) -> dict:
    """广度优先：队列，同一 (实体, 深度) 只入队一次，弹出第一个目标即返回。"""
    ctx = s.ctx
    res = new_result("BFS", ctx)
    t0 = time.perf_counter()
    root = start_state(ctx.topic)
    rk = state_key(root)
    s.tree_add(rk, None, root, None, None, None, "frontier")
    queue = deque([root])
    seen = {(root.entity, 0)}
    parent: dict[tuple, tuple] = {}
    while queue and res["expanded"] < s.max_expanded:
        st = queue.popleft()
        key = state_key(st)
        res["expanded"] += 1
        res["exp_pairs"].append([st.depth, st.entity])
        s.tree_set(key, status="expanded")
        if s.is_goal(st):
            res["path"] = _trace(parent, key)
            res["answer"] = st.entity
            res["found"] = True
            s.tree_set(key, status="goal")
            break
        if st.depth >= ctx.hops:
            continue
        for g, others in s.candidate_groups(st).items():
            act0 = Action(g[0], g[1], "")
            for o in others:
                if (o, st.depth + 1) in seen:
                    continue
                seen.add((o, st.depth + 1))
                act = act0._replace(other=o)
                parent[(o, st.depth + 1, g)] = (key, act)
                queue.append(State(o, st.depth + 1, st.ents + (o,), st.steps + (g,)))
                res["generated"] += 1
                s.tree_add((o, st.depth + 1, g), key, queue[-1], act, None, None, "frontier")
    return _finalize(res, s, t0)


def astar(s: Searcher, on_child: Callable[[State, State, Action, Verdict], None] | None = None) -> dict:
    """A* 型最佳优先：f(n) = g(n) − V(n)，g 是已走跳数，V 是启发函数给出的价值。
    同一 (实体, 深度, 上一步的组) 只扩展一次。on_child 在每个生成的子节点上回调一次。"""
    ctx = s.ctx
    res = new_result("A*", ctx)
    t0 = time.perf_counter()
    root = start_state(ctx.topic)
    rk = state_key(root)
    s.tree_add(rk, None, root, None, None, None, "frontier")
    heap: list[tuple] = [(0.0, 0, 0, root, None, None)]
    best_f: dict[tuple, float] = {rk: 0.0}
    popped: set[tuple] = set()
    parent: dict[tuple, tuple] = {}
    tie = 0
    while heap and res["expanded"] < s.max_expanded:
        _f, _d, _t, st, act, _v = heapq.heappop(heap)
        key = state_key(st)
        if key in popped:
            continue
        popped.add(key)
        res["expanded"] += 1
        res["exp_pairs"].append([st.depth, st.entity])
        s.tree_set(key, status="expanded")
        if s.is_goal(st):
            res["path"] = _trace(parent, key)
            res["answer"] = st.entity
            res["found"] = True
            s.tree_set(key, status="goal")
            break
        if st.depth >= ctx.hops:
            continue
        for (child, cact, v) in s.children(st, allow_api=True):
            res["generated"] += 1
            if on_child is not None:
                on_child(st, child, cact, v)
            val = s.value(st, child, cact, v)
            nf = child.depth - val
            ck = state_key(child)
            if nf < best_f.get(ck, float("inf")) - 1e-9:
                best_f[ck] = nf
                parent[ck] = (key, cact)
                tie += 1
                heapq.heappush(heap, (nf, child.depth, tie, child, cact, v))
                s.tree_add(ck, key, child, cact, v, val, "frontier")
    return _finalize(res, s, t0)


def mcts(s: Searcher, iterations: int = 100, c_puct: float = 1.5, tau: float = 1.0, seed: int = 0) -> dict:
    """蒙特卡洛树搜索：UCT 选择带上先验 P（子节点价值的 softmax），模拟阶段按价值的 softmax
    采样走到指定跳数，回报是整条路径逐步价值的 sigmoid 均值。答案取被访问最多的目标节点。
    只有在第一次展开某个树节点时调用判断器，模拟阶段只查缓存。"""
    ctx = s.ctx
    res = new_result("MCTS", ctx)
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    root = start_state(ctx.topic)
    nodes = [dict(st=root, parent=None, action=None, children=[], N=0, W=0.0, untried=None,
                  goal=s.is_goal(root), P=1.0, q=0.5, opened=False)]
    s.tree_add(state_key(root), None, root, None, None, None, "frontier")

    def sig(x: float) -> float:
        return 1.0 / (1.0 + math.exp(-x))

    def open_node(i: int) -> None:
        node = nodes[i]
        if node["opened"]:
            return
        node["opened"] = True
        res["exp_pairs"].append([node["st"].depth, node["st"].entity])
        s.tree_set(state_key(node["st"]), status="expanded")
        node["untried"] = []
        if node["st"].depth >= ctx.hops:
            return
        kids = s.children(node["st"], allow_api=True)
        if not kids:
            return
        vals = np.array([s.value(node["st"], ch, act, v) for (ch, act, v) in kids])
        z = vals / tau
        z -= z.max()
        p = np.exp(z)
        p /= p.sum()
        for j in np.argsort(-p, kind="stable"):
            ch, act, v = kids[j]
            nodes.append(dict(st=ch, parent=i, action=act, children=[], N=0, W=0.0, untried=None,
                              goal=s.is_goal(ch), P=float(p[j]), q=sig(float(vals[j])), opened=False))
            node["children"].append(len(nodes) - 1)
            node["untried"].append(len(nodes) - 1)   # 先验高的在栈顶
            s.tree_add(state_key(ch), state_key(node["st"]), ch, act, v, float(vals[j]), "frontier")

    def puct_select(i: int) -> int:
        node = nodes[i]
        sqrt_n = math.sqrt(max(node["N"], 1))
        best, best_v = None, -float("inf")
        for ci in node["children"]:
            c = nodes[ci]
            u = c_puct * c["P"] * sqrt_n / (1.0 + c["N"])
            score = c["W"] / c["N"] + u
            if score > best_v:
                best_v, best = score, ci
        return best

    def rollout(i: int) -> float:
        qualities = []
        j = i
        while j is not None:
            qualities.append(nodes[j]["q"])
            j = nodes[j]["parent"]
        qualities.reverse()
        st = nodes[i]["st"]
        while st.depth < ctx.hops:
            kids = s.children(st, allow_api=False)
            if not kids:
                break
            vals = np.array([s.value(st, ch, act, v) for (ch, act, v) in kids]) / tau
            vals -= vals.max()
            w = np.exp(vals)
            w /= w.sum()
            pick = int(rng.choice(len(kids), p=w))
            ch, _act, _v = kids[pick]
            qualities.append(sig(float(vals[pick] * tau)))
            st = ch
        return float(np.mean(qualities))

    res["expanded"] = 0
    for _ in range(iterations):
        i = 0
        while True:                                   # 选择
            open_node(i)
            if nodes[i]["untried"]:
                i = nodes[i]["untried"].pop()
                break
            if not nodes[i]["children"]:
                break
            i = puct_select(i)
        open_node(i)                                  # 展开
        r = rollout(i)                                # 模拟
        j = i
        while True:                                   # 回传
            nodes[j]["N"] += 1
            nodes[j]["W"] += r
            j = nodes[j]["parent"]
            if j is None:
                break
    res["expanded"] = sum(1 for n in nodes if n["opened"])
    res["generated"] = len(nodes) - 1
    if s.tree is not None:
        for n in nodes:
            s.tree_set(state_key(n["st"]), visits=n["N"])
    goals = [i for i, n in enumerate(nodes) if n["goal"]]
    if goals:
        best = max(goals, key=lambda i: (nodes[i]["N"], nodes[i]["W"] / max(nodes[i]["N"], 1)))
        steps = []
        j = best
        while nodes[j]["parent"] is not None:
            a = nodes[j]["action"]
            steps.append([a.rel, a.direction, nodes[j]["st"].entity])
            j = nodes[j]["parent"]
        steps.reverse()
        res["path"] = steps
        res["answer"] = nodes[best]["st"].entity
        res["found"] = True
        s.tree_set(state_key(nodes[best]["st"]), status="goal")
    return _finalize(res, s, t0)
