"""MetaQA 数据集：加载知识库、读取问答、由问题类型标签推出金标关系链、分层抽样。

数据是下载来的文本（data/metaqa_raw/），按不可信数据处理：这里只做逐行切分和查表，
不执行文件里的任何内容。每个问题恰好有一个方括号标注的主题实体。
问题类型标签形如 movie_to_actor_to_movie_to_year，把相邻两个词查表就得到金标关系链，
例如 movie->actor 是 starred_actors 正向，actor->movie 是 starred_actors 逆向。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .config import DATA_DIR
from .graph import Group, KnowledgeGraph

RAW_DIR = DATA_DIR / "metaqa_raw"
SAMPLES_PATH = DATA_DIR / "metaqa" / "samples.json"
HOPS = ("1-hop", "2-hop", "3-hop")

# 关系 -> (头实体类型, 尾实体类型)。演员、导演、编剧统一记为 person，避免类型冲突。
RELATION_TYPES: dict[str, tuple[str, str]] = {
    "directed_by": ("movie", "person"),
    "written_by": ("movie", "person"),
    "starred_actors": ("movie", "person"),
    "release_year": ("movie", "year"),
    "in_language": ("movie", "language"),
    "has_genre": ("movie", "genre"),
    "has_tags": ("movie", "tag"),
    "has_imdb_rating": ("movie", "rating"),
    "has_imdb_votes": ("movie", "votes"),
}

# 问题类型标签里相邻两个词 -> (关系, 方向)
STEP_TABLE: dict[tuple[str, str], Group] = {
    ("movie", "actor"): ("starred_actors", "+"), ("actor", "movie"): ("starred_actors", "-"),
    ("movie", "director"): ("directed_by", "+"), ("director", "movie"): ("directed_by", "-"),
    ("movie", "writer"): ("written_by", "+"), ("writer", "movie"): ("written_by", "-"),
    ("movie", "year"): ("release_year", "+"), ("year", "movie"): ("release_year", "-"),
    ("movie", "language"): ("in_language", "+"), ("language", "movie"): ("in_language", "-"),
    ("movie", "genre"): ("has_genre", "+"), ("genre", "movie"): ("has_genre", "-"),
    ("movie", "tag"): ("has_tags", "+"), ("tag", "movie"): ("has_tags", "-"),
    ("movie", "tags"): ("has_tags", "+"), ("tags", "movie"): ("has_tags", "-"),
    ("movie", "imdbrating"): ("has_imdb_rating", "+"), ("imdbrating", "movie"): ("has_imdb_rating", "-"),
    ("movie", "imdbvotes"): ("has_imdb_votes", "+"), ("imdbvotes", "movie"): ("has_imdb_votes", "-"),
}

# 手工词表：关系在英文问句里的说法（正则，在小写问句上匹配）。评分和评分人数不会出现在问句里。
METAQA_KEYWORDS: dict[str, list[str]] = {
    "directed_by": [r"re:\bdirect"],
    "written_by": [r"re:\bwrote\b|writ"],
    "starred_actors": [r"re:\bact(ed|or|ors|ress|resses|s|ing)?\b|\bstar(red|s|ring)?\b"],
    "release_year": [r"re:releas|\byears?\b|\bwhen\b"],
    "in_language": [r"re:language|spoken"],
    "has_genre": [r"re:genre|\btypes?\b|\bkind of\b"],
    "has_tags": [r"re:describ|\babout\b|few words|\btags?\b"],
    "has_imdb_rating": [r"re:\bthink of\b|\bany good\b|\brat(ed|ing|ings)\b"],
    "has_imdb_votes": [r"re:\bpopular\b|\bnumber of votes\b"],
}

METAQA_GLOSSARY = """directed_by：电影的导演
written_by：电影的编剧
starred_actors：出演电影的演员
release_year：电影的上映年份
in_language：电影的对白语言
has_genre：电影的类型（如喜剧、动作）
has_tags：电影的题材标签（几个关键词）
has_imdb_rating：电影的 IMDb 评分
has_imdb_votes：电影在 IMDb 上的评分人数"""

# 每个跳数、每个划分抽多少题（训练集里随机、按问题类型分层）
SAMPLE_SIZES: dict[str, int] = {"train": 150, "val": 100, "test": 200}
SAMPLE_SEED = 20261220

_TOPIC = re.compile(r"\[([^\]]+)\]")


def qtype_to_chain(qtype: str) -> list[list[str]]:
    words = qtype.strip().split("_to_")
    chain = []
    for a, b in zip(words, words[1:]):
        if (a, b) not in STEP_TABLE:
            raise ValueError(f"问题类型标签里有不认识的步骤：{qtype}")
        chain.append(list(STEP_TABLE[(a, b)]))
    return chain


def load_metaqa_kg(raw_dir: Path = RAW_DIR) -> tuple[KnowledgeGraph, dict[str, str]]:
    """读 kb.txt 建图谱。同时返回"小写名 -> 规范名"的查找表：训练集里部分主题实体是小写的。"""
    kg = KnowledgeGraph()
    for r, (ht, tt) in RELATION_TYPES.items():
        kg.declare_relation(r, ht, tt)
    bad = 0
    with open(raw_dir / "kb.txt", encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("|")
            if len(parts) != 3 or parts[1] not in RELATION_TYPES or not all(parts):
                bad += 1
                continue
            kg.add_triple(parts[0], parts[1], parts[2])
    kg.finalize()
    lower_map: dict[str, str] = {}
    for name in kg.entities():
        lower_map.setdefault(name.lower(), name)
    kg.metaqa_bad_lines = bad
    return kg, lower_map


def read_split(raw_dir: Path, hops: str, split: str) -> list[dict]:
    """读一个跳数、一个划分的全部问题（还没解析主题实体）。split 取 train / val / test，val 对应官方的 dev。"""
    name = "dev" if split == "val" else split
    base = raw_dir / hops
    with open(base / "vanilla" / f"qa_{name}.txt", encoding="utf-8") as f:
        qa_lines = f.read().split("\n")
    with open(base / f"qa_{name}_qtype.txt", encoding="utf-8") as f:
        qtype_lines = f.read().split("\n")
    if qa_lines and qa_lines[-1] == "":
        qa_lines.pop()
    if qtype_lines and qtype_lines[-1] == "":
        qtype_lines.pop()
    if len(qa_lines) != len(qtype_lines):
        raise ValueError(f"{hops}/{name}：问答文件 {len(qa_lines)} 行，类型文件 {len(qtype_lines)} 行，对不上")
    out = []
    for i, (line, qtype) in enumerate(zip(qa_lines, qtype_lines)):
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) != 2:
            continue
        m = _TOPIC.findall(parts[0])
        if len(m) != 1:
            continue
        out.append({
            "id": f"metaqa:{hops}:{split}:{i}",
            "dataset": "metaqa", "hops": int(hops[0]), "split": split, "line": i,
            "text": parts[0], "topic_raw": m[0], "answers_raw": parts[1].split("|"),
            "qtype": qtype.strip(),
        })
    return out


def resolve_questions(records: list[dict], kg: KnowledgeGraph, lower_map: dict[str, str]) -> tuple[list[dict], dict]:
    """把主题实体和答案解析成知识库里的规范名，补上金标关系链。解析不了的丢弃并计数。"""
    out = []
    dropped = {"topic_missing": 0, "answer_missing": 0, "bad_qtype": 0}
    for r in records:
        topic = r["topic_raw"] if r["topic_raw"] in kg.entity_type else lower_map.get(r["topic_raw"].lower())
        if topic is None:
            dropped["topic_missing"] += 1
            continue
        answers = []
        missing = False
        for a in r["answers_raw"]:
            if a in kg.entity_type:
                answers.append(a)
            elif a.lower() in lower_map:
                answers.append(lower_map[a.lower()])
            else:
                missing = True
        if missing:
            dropped["answer_missing"] += 1
            continue
        try:
            chain = qtype_to_chain(r["qtype"])
        except ValueError:
            dropped["bad_qtype"] += 1
            continue
        q = dict(r)
        q.pop("topic_raw")
        q.pop("answers_raw")
        q.update({"topic": topic, "gold_answers": sorted(set(answers)), "gold_rel_path": chain,
                  "answer_type": None, "template": r["qtype"], "path_rule": "no_return"})
        out.append(q)
    return out, dropped


def chain_answers(kg: KnowledgeGraph, topic: str, chain: list[list[str]]) -> set[str]:
    frontier = {topic}
    for (r, d) in chain:
        nxt: set[str] = set()
        for e in frontier:
            nxt.update(kg.neighbor_groups(e).get((r, d), ()))
        frontier = nxt
    return frontier


def load_metaqa(samples_path: Path | None = SAMPLES_PATH, raw_dir: Path = RAW_DIR,
                with_kg: bool = True) -> tuple[KnowledgeGraph | None, list[dict]]:
    """按抽样文件载入 MetaQA 的样本问题。"""
    picked = json.loads(Path(samples_path).read_text(encoding="utf-8"))["picked"]
    kg, lower_map = load_metaqa_kg(raw_dir)
    questions: list[dict] = []
    for hops in HOPS:
        for split in ("train", "val", "test"):
            wanted = set(picked[hops][split])
            records = [r for r in read_split(raw_dir, hops, split) if r["line"] in wanted]
            resolved, _ = resolve_questions(records, kg, lower_map)
            questions.extend(resolved)
    return (kg if with_kg else None), questions


def metaqa_rel_sim(text: str) -> dict[str, float]:
    from .features import relation_similarity
    return relation_similarity(text, METAQA_KEYWORDS, fuzzy=False)
