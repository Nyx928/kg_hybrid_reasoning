"""知识图谱的统一表示：实体、带类型的关系、三元组和邻接索引。

自建医疗小图谱和 MetaQA 电影图谱都用同一个类。搜索时的一步动作写成 Action(关系, 方向, 对端实体)，
方向 '+' 表示沿关系从头实体走到尾实体，'-' 表示逆着走。同一个实体沿同一 (关系, 方向) 能到达的
实体放在一组里，大模型按"组"做判断，不逐条边判断。
"""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Iterable, Iterator, NamedTuple


class Action(NamedTuple):
    rel: str
    direction: str  # '+' 正向，'-' 逆向
    other: str      # 走这一步到达的实体

    @property
    def group(self) -> tuple[str, str]:
        return (self.rel, self.direction)


Group = tuple[str, str]  # (关系, 方向)


class KnowledgeGraph:
    def __init__(self) -> None:
        self.relations: dict[str, tuple[str | None, str | None]] = {}
        self.entity_type: dict[str, str | None] = {}
        self._out: dict[str, list[tuple[str, str]]] = defaultdict(list)  # 头 -> [(关系, 尾)]
        self._inc: dict[str, list[tuple[str, str]]] = defaultdict(list)  # 尾 -> [(关系, 头)]
        self._groups_cache: dict[str, dict[Group, list[str]]] = {}
        self.n_triples = 0
        self.type_conflicts = 0
        self._dist: dict[str, dict[str, int]] = {}

    def declare_relation(self, name: str, head_type: str | None = None, tail_type: str | None = None) -> None:
        self.relations[name] = (head_type, tail_type)

    def _assign_type(self, entity: str, typ: str | None) -> None:
        prev = self.entity_type.get(entity)
        if prev is None:
            self.entity_type[entity] = typ
        elif typ is not None and prev != typ:
            self.type_conflicts += 1

    def add_triple(self, h: str, r: str, t: str) -> None:
        ht, tt = self.relations[r]
        self._assign_type(h, ht)
        self._assign_type(t, tt)
        self._out[h].append((r, t))
        self._inc[t].append((r, h))
        self.n_triples += 1

    def finalize(self) -> None:
        """排好邻接表的顺序，保证每次运行的遍历顺序一致。"""
        for adj in (self._out, self._inc):
            for name in adj:
                adj[name].sort()
        self._groups_cache.clear()

    # ---------- 查询 ----------

    def type_of(self, entity: str) -> str | None:
        return self.entity_type.get(entity)

    def degree(self, entity: str) -> int:
        return len(self._out.get(entity, ())) + len(self._inc.get(entity, ()))

    def entities(self) -> list[str]:
        return sorted(self.entity_type)

    def entities_of_type(self, typ: str) -> list[str]:
        return sorted(e for e, t in self.entity_type.items() if t == typ)

    def neighbor_groups(self, entity: str) -> dict[Group, list[str]]:
        """实体的所有出边按 (关系, 方向) 分组，组内和组间都排好序。"""
        cached = self._groups_cache.get(entity)
        if cached is not None:
            return cached
        groups: dict[Group, list[str]] = defaultdict(list)
        for (r, t) in self._out.get(entity, ()):
            groups[(r, "+")].append(t)
        for (r, h) in self._inc.get(entity, ()):
            groups[(r, "-")].append(h)
        out = {g: groups[g] for g in sorted(groups)}
        self._groups_cache[entity] = out
        return out

    def actions(self, entity: str) -> Iterator[Action]:
        for (r, d), others in self.neighbor_groups(entity).items():
            for o in others:
                yield Action(r, d, o)

    # ---------- 类型距离 ----------

    def build_type_distances(self, max_depth: int = 8) -> None:
        """对每种实体类型做一次多源 BFS（无向），得到每个实体到该类型最近节点的跳数。
        超过 max_depth 的不记录，查询时按 max_depth 处理。"""
        self._dist.clear()
        types = sorted({t for t in self.entity_type.values() if t is not None})
        for typ in types:
            dist: dict[str, int] = {e: 0 for e in self.entities_of_type(typ)}
            queue = deque(dist)
            while queue:
                cur = queue.popleft()
                if dist[cur] >= max_depth:
                    continue
                for others in self.neighbor_groups(cur).values():
                    for o in others:
                        if o not in dist:
                            dist[o] = dist[cur] + 1
                            queue.append(o)
            self._dist[typ] = dist

    def dist_to_type(self, entity: str, typ: str, max_depth: int = 8) -> int:
        return self._dist.get(typ, {}).get(entity, max_depth)

    # ---------- 统计 ----------

    def stats(self) -> dict:
        by_type: dict[str, int] = defaultdict(int)
        for t in self.entity_type.values():
            by_type[str(t)] += 1
        by_rel: dict[str, int] = defaultdict(int)
        for triples in self._out.values():
            for (r, _t) in triples:
                by_rel[r] += 1
        return {
            "n_entities": len(self.entity_type),
            "n_triples": self.n_triples,
            "n_relations": len(self.relations),
            "entities_by_type": dict(sorted(by_type.items())),
            "triples_by_relation": dict(sorted(by_rel.items())),
            "type_conflicts": self.type_conflicts,
        }


def iter_paths(kg: KnowledgeGraph, start: str, rel_chain: list[Group]) -> Iterator[list[str]]:
    """沿给定的 (关系, 方向) 序列枚举从 start 出发、不走回头路的全部实体路径。"""
    def dfs(entity: str, idx: int, path: list[str]) -> Iterator[list[str]]:
        if idx == len(rel_chain):
            yield list(path)
            return
        for other in kg.neighbor_groups(entity).get(rel_chain[idx], ()):
            if other in path:
                continue
            path.append(other)
            yield from dfs(other, idx + 1, path)
            path.pop()

    yield from dfs(start, 0, [start])


def reachable_levels(kg: KnowledgeGraph, start: str, rel_chain: list[Group]) -> list[set[str]]:
    """沿关系序列逐层做集合式扩展，返回每一层能到达的实体集合（第 0 层只有 start）。
    用来算"金标对齐位置"，比枚举路径省内存。"""
    levels: list[set[str]] = [{start}]
    for group in rel_chain:
        nxt: set[str] = set()
        for e in levels[-1]:
            nxt.update(kg.neighbor_groups(e).get(group, ()))
        levels.append(nxt)
    return levels


def gold_edges(kg: KnowledgeGraph, start: str, rel_chain: list[Group]) -> set[tuple[str, str, str, str]]:
    """金标关系链上的全部边 (起点, 关系, 方向, 终点)（集合式扩展，不排除回头路）。"""
    edges: set[tuple[str, str, str, str]] = set()
    frontier = {start}
    for (rel, d) in rel_chain:
        nxt: set[str] = set()
        for e in frontier:
            for o in kg.neighbor_groups(e).get((rel, d), ()):
                edges.add((e, rel, d, o))
                nxt.add(o)
        frontier = nxt
    return edges


def chain_gold_no_return(kg: KnowledgeGraph, start: str, rel_chain: list[Group]) -> tuple[list[set[str]], set[tuple[str, str, str]]]:
    """沿关系链走"不回到起点实体"的路径（MetaQA 官方答案的生成规则，已逐题核对）。

    返回 (每一层的合法节点集合, 落在这些路径上的 (起点, 关系, 方向))。
    一个 (起点, 关系, 方向) 组算落在金标上，当且仅当沿它走至少能到一个不是起点的实体。
    """
    valid: list[set[str]] = [{start}]
    keys: set[tuple[str, str, str]] = set()
    for (r, d) in rel_chain:
        nxt: set[str] = set()
        for e in valid[-1]:
            succ = [x for x in kg.neighbor_groups(e).get((r, d), ()) if x != start]
            if succ:
                nxt.update(succ)
                keys.add((e, r, d))
        valid.append(nxt)
    return valid, keys
