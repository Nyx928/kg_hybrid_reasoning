"""演示系统后端（FastAPI）：输入一个问题，返回答案、推理路径、搜索树和幻觉标记。

两种运行模式：
  只查缓存（默认）  判断器需要大模型判断时，只查本机已有的内容缓存（results/llm_cache.sqlite），
                    查不到就按"没有大模型信息"处理。整个过程不向 DeepSeek 发任何请求，不花钱。
  现场调用          请求里带 live=true 才启用。真实调用走 kgreason.llm 的客户端（和实验同一套存档、
                    预算护栏），每一次运行有自己的费用上限 DEMO_RUN_CAP_CNY，页面会显示这一次
                    真实调用了多少次、花了多少钱。
启动方式见 scripts/demo.py。只监听本机 127.0.0.1。
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from kgreason.calibration import FewShotCalibrator
from kgreason.config import ARCHIVE_DIR, BUDGET_CAP_CNY, CACHE_PATH, ENV_PATH, RESULTS_DIR, load_env, now_bj
from kgreason.contrastive import ContrastiveRetriever
from kgreason.datasets import load_dataset, split
from kgreason.evaluate import score_row
from kgreason.features import HAND_THETA, LLM_WEIGHT_UNCALIBRATED, QuestionContext
from kgreason.llm import BudgetExceeded, DeepSeekClient, LLMError, LLMResult, spent_so_far
from kgreason.llm.client import request_fingerprint
from kgreason.llm_judge import JudgeFactory
from kgreason.metaqa import metaqa_rel_sim
from kgreason.questions_medical import estimate_hops, longest_entity_match
from kgreason.search import Searcher, astar

WEB_DIR = Path(__file__).resolve().parent / "web"
DEMO_RUN_CAP_CNY = 0.10          # 现场调用时，每一次运行最多花多少钱（元）
MAX_TREE_NODES = 1500            # 页面最多画多少个节点
BUDGET = {"medical": 3000, "metaqa": 1000}
SYSTEMS = ("Hybrid", "A*-GA+LLM+CT", "A*-GA+LLM", "A*-GA")


@asynccontextmanager
async def lifespan(_app):
    threading.Thread(target=preload, daemon=True).start()
    yield


app = FastAPI(title="知识图谱混合推理演示", lifespan=lifespan)


# ---------- 只查缓存的客户端 ----------

class CacheOnlyClient:
    """接口和 DeepSeekClient 的 peek / chat 一致，但从不发请求。chat 查不到时返回空正文（按没有大模型信息处理）。"""

    def __init__(self, model: str, cache_path: Path = CACHE_PATH) -> None:
        self.model = model
        self._conn = sqlite3.connect(cache_path, check_same_thread=False)
        self._lock = threading.Lock()
        self.n_hits = 0
        self.n_misses = 0

    def _body(self, messages: list[dict[str, str]], max_tokens: int) -> dict:
        # 和 kgreason.llm.client.DeepSeekClient._body 保持一致，指纹才对得上
        return {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": max_tokens,
                "stream": False, "thinking": {"type": "disabled"}}

    def peek(self, messages: list[dict[str, str]], max_tokens: int) -> str | None:
        fp = request_fingerprint(self.model, self._body(messages, max_tokens))
        with self._lock:
            row = self._conn.execute("SELECT response_raw FROM llm_cache WHERE fp = ?", (fp,)).fetchone()
        if row is None:
            return None
        try:
            return json.loads(row[0])["choices"][0]["message"].get("content") or ""
        except (ValueError, KeyError, IndexError, TypeError):
            return None

    def chat(self, messages: list[dict[str, str]], max_tokens: int = 32) -> LLMResult:
        content = self.peek(messages, max_tokens)
        with self._lock:
            if content is None:
                self.n_misses += 1
            else:
                self.n_hits += 1
        return LLMResult(content=content or "", finish_reason=None, usage={}, source="cache" if content else "none",
                         cost_all_peak=0.0, cost_by_time=0.0, latency_s=0.0, model_reported=None)


class _Proxy:
    """把判断器的 judge 方法换成包装后的版本，其余属性（计数器等）照旧转发。"""

    def __init__(self, inner, judge_fn) -> None:
        self._inner = inner
        self.judge = judge_fn

    def __getattr__(self, name):
        return getattr(self._inner, name)


# ---------- 每个数据集的加载（图谱、GA 权重、案例库、校准器） ----------

class Bundle:
    def __init__(self, name: str) -> None:
        self.name = name
        self.kg, self.questions, self.rel_sim_fn, self.glossary = load_dataset(name)
        self.train = split(self.questions, "train")
        self.lower_map = {}
        for e in self.kg.entities():
            self.lower_map.setdefault(e.lower(), e)
        full = RESULTS_DIR / "full" / name
        self.theta_ga = dict(HAND_THETA)
        ga = full / "ga.json"
        if ga.is_file():
            self.theta_ga.update(json.loads(ga.read_text(encoding="utf-8"))["theta"])
        self.cal = None
        self.cal_info = None
        cal_path = full / "calibration.json"
        if cal_path.is_file():                       # 没有校准器时，Hybrid 退化为只用先验权重加大模型分数
            cal = json.loads(cal_path.read_text(encoding="utf-8"))
            if cal.get("complete"):
                info = cal["fits"][str(cal["calib_n"])]
                c = FewShotCalibrator()
                c.mu_pos, c.mu_neg = float(info["mu_pos"]), float(info["mu_neg"])
                c.w_llm, c.w_ct = float(info["w_llm"]), float(info["w_ct"])
                self.cal, self.cal_info = c, info
        t0 = time.perf_counter()
        ret = ContrastiveRetriever(self.kg, list(self.kg.relations), self.rel_sim_fn)
        self.retriever_info = ret.collect(self.train, self.theta_ga, max_expanded=600)
        self.retriever = ret
        self.load_s = round(time.perf_counter() - t0, 2)
        self.lock = threading.Lock()

    def theta(self, system: str) -> dict:
        unc = dict(self.theta_ga, llm=LLM_WEIGHT_UNCALIBRATED, contrast=0.0)
        hyb = dict(self.theta_ga, llm=self.cal.w_llm if self.cal else 0.0, contrast=self.cal.w_ct if self.cal else 0.0)
        return {"A*-GA": dict(self.theta_ga), "A*-GA+LLM": unc, "A*-GA+LLM+CT": unc, "Hybrid": hyb}[system]


_bundles: dict[str, Bundle] = {}
_bundles_lock = threading.Lock()
_bundles_loading: dict[str, threading.Lock] = {}


def bundle(name: str) -> Bundle:
    with _bundles_lock:
        b = _bundles.get(name)
        if b is not None:
            return b
        loading = _bundles_loading.setdefault(name, threading.Lock())
    with loading:                                 # 每个数据集单独加锁：加载 MetaQA 时不影响医疗数据集的请求
        b = _bundles.get(name)
        if b is None:
            b = _bundles[name] = Bundle(name)
        return b


def preload() -> None:
    """服务启动后在后台先把两个数据集加载好，页面第一次请求不用等。"""
    for name in BUDGET:
        try:
            bundle(name)
        except Exception:  # noqa: BLE001 - 预加载失败不影响服务启动，等请求时再报错
            pass


# ---------- 请求 ----------

class RunRequest(BaseModel):
    dataset: str = "medical"
    system: str = "Hybrid"
    qid: str = ""
    text: str = ""
    live: bool = False


def parse_free_text(b: Bundle, text: str) -> dict | None:
    """自由输入的问题：用项目里已有的问句理解规则找出起点实体和跳数，拼成一条问题记录（没有金标）。"""
    if b.name == "medical":
        ents = longest_entity_match(b.kg, text)
        if len(ents) != 1:
            return None
        hops = estimate_hops(text)
    else:
        m = re.findall(r"\[([^\]]+)\]", text)
        if len(m) != 1 or m[0].lower() not in b.lower_map:
            return None
        ents = [b.lower_map[m[0].lower()]]
        hops = sum(1 for v in metaqa_rel_sim(text).values() if v > 0)
    if not 1 <= hops <= 4:
        return None
    return {"id": "free-text", "dataset": b.name, "template": None, "text": text.strip(), "topic": ents[0], "hops": hops,
            "answer_type": None, "gold_rel_path": None, "gold_answers": [], "gold_paths": None,
            "path_rule": "simple" if b.name == "medical" else "no_return"}


def make_judge_factory(b: Bundle, client, system: str, states: dict):
    """判断器工厂：在实验用的 JudgeFactory 外面包一层，把每个展开节点上各组的大模型判断和检索证据记下来，
    键是（已走实体序列, 已走步骤），页面点一个树节点时按路径查。"""

    with_retriever = system in ("Hybrid", "A*-GA+LLM+CT")

    def factory(question: dict):
        inner = JudgeFactory(client, glossary=b.glossary, retriever=b.retriever if with_retriever else None,
                             calibrator=b.cal if system == "Hybrid" else None, prune=True)(question)

        def j(state, groups, allow_api, _inner=inner):
            verdicts = _inner.judge(state, groups, allow_api)
            if allow_api:
                items, ev = [], []
                for g, v in verdicts.items():
                    items.append({"group": list(g), "n": len(groups[g]), "legal": v.legal, "raw_legal": v.raw_legal,
                                  "raw_score": None if v.raw_score is None else round(v.raw_score, 3),
                                  "score": round(v.score, 3), "has_llm": v.has_llm,
                                  "contrast": round(v.contrast, 3) if v.has_contrast else None,
                                  "flagged": v.flagged, "rescued": v.rescued, "source": v.source})
                    if with_retriever and ((v.has_contrast and v.has_llm) or v.source == "filtered"):
                        ev.append({"group": list(g), **(b.retriever.evidence(question, state, g) or {})})
                states[(state.ents, state.steps)] = {"path": list(state.ents), "steps": [list(s) for s in state.steps],
                                                     "judgments": items, "evidence": ev}
            return verdicts

        return _Proxy(inner, j)

    return factory


def run(req: RunRequest) -> dict:
    if req.dataset not in BUDGET:
        raise HTTPException(400, "不认识的数据集")
    if req.system not in SYSTEMS:
        raise HTTPException(400, "不认识的系统")
    b = bundle(req.dataset)
    q = None
    if req.qid:
        q = next((x for x in b.questions if x["id"] == req.qid), None)
        if q is None:
            raise HTTPException(400, "找不到这道题")
    elif req.text.strip():
        q = next((x for x in b.questions if x["text"].strip() == req.text.strip()), None)
        if q is None:
            q = parse_free_text(b, req.text)
            if q is None:
                raise HTTPException(400, "没能从问句里认出起点实体：医疗问题里要恰好出现一个图谱里的实体名；"
                                         "MetaQA 的问题要把主题实体放在方括号里")
    else:
        raise HTTPException(400, "请选择或输入一个问题")

    model = load_env(ENV_PATH)["LLM_MODEL"]
    client = CacheOnlyClient(model)
    live_client = None
    if req.live:
        spent = spent_so_far(ARCHIVE_DIR)[0]
        live_client = DeepSeekClient(load_env(ENV_PATH), run_name=f"demo_{now_bj().strftime('%m%d-%H%M%S')}",
                                     archive_dir=ARCHIVE_DIR, cache_path=CACHE_PATH,
                                     budget_cap_cny=min(BUDGET_CAP_CNY, spent + DEMO_RUN_CAP_CNY), max_concurrency=1)
        client = live_client

    theta = b.theta(req.system)
    states: dict = {}
    factory = make_judge_factory(b, client, req.system, states) if req.system != "A*-GA" else None
    # 和 evaluate.run_one 相同的搜索流程；这里不经过它，是因为自由输入的问题没有金标，不能走它里面的对错判定
    ctx = QuestionContext(b.kg, q, theta, rel_sim=b.rel_sim_fn(q["text"]))
    judge = factory(q) if factory is not None else None
    try:
        s = Searcher(ctx, judge.judge if judge is not None else None, max_expanded=BUDGET[req.dataset], capture_tree=True)
        row = astar(s)
    except BudgetExceeded as exc:                 # 现场调用撞到这一次运行的费用上限：请求没有发出
        raise HTTPException(402, f"这一次运行的费用到了上限 {DEMO_RUN_CAP_CNY} 元，后面的请求没有发出：{exc}") from exc
    except LLMError as exc:                       # 接口报错
        raise HTTPException(502, f"大模型接口报错：{exc}") from exc
    finally:
        if live_client is not None:
            live_client.close()
    if judge is not None:
        row["llm_usage"] = dict(judge.counters)
    if q.get("gold_rel_path"):
        score_row(row, q, b.kg)
    tree = row["tree"] or []
    return {
        "question": {k: q.get(k) for k in ("id", "text", "topic", "hops", "template", "answer_type", "gold_answers")},
        "dataset": b.name, "system": req.system, "theta": theta,
        "answer": row["answer"], "found": row["found"], "correct": row.get("correct"),
        "path": [{"rel": r, "dir": d, "entity": e} for (r, d, e) in (row["path"] or [])],
        "expanded": row["expanded"], "generated": row["generated"], "time_s": row["time_s"],
        "tree": tree[:MAX_TREE_NODES], "tree_truncated": max(len(tree) - MAX_TREE_NODES, 0),
        "states": list(states.values()),
        "judge_stats": row.get("judge_stats"),
        "usage": {
            "mode": "live" if req.live else "cache-only",
            "api_calls": live_client.n_api_calls if live_client else 0,
            "cache_hits": live_client.n_cache_hits if live_client else client.n_hits,
            "cache_misses": 0 if live_client else client.n_misses,
            "cost_cny": round(live_client.spent_cny, 6) if live_client else 0.0,
            "run_cap_cny": DEMO_RUN_CAP_CNY, "requests": row.get("llm_usage", {}).get("api_requests", 0),
        },
        "config": {"calibrated": b.cal is not None, "calibrator": b.cal_info, "casebase": b.retriever_info,
                   "theta_ga": b.theta_ga},
    }


# ---------- 路由 ----------

@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/datasets")
def datasets() -> dict:
    out = []
    for name in ("medical", "metaqa"):
        b = bundle(name)
        out.append({"name": name, "n_questions": len(b.questions), "calibrated": b.cal is not None,
                    "kg": b.kg.stats(), "casebase": b.retriever_info, "calibrator": b.cal_info})
    return {"datasets": out, "live_cap_cny": DEMO_RUN_CAP_CNY, "budget_cap_cny": BUDGET_CAP_CNY}


@app.get("/api/questions")
def questions(dataset: str, split_name: str = "test", limit: int = 400) -> dict:
    b = bundle(dataset)
    qs = [x for x in b.questions if split_name == "all" or x["split"] == split_name]
    return {"questions": [{"id": x["id"], "text": x["text"], "hops": x["hops"], "template": x.get("template"),
                           "n_answers": len(x["gold_answers"])} for x in qs[:limit]]}


@app.post("/api/run")
def run_api(req: RunRequest) -> dict:
    with bundle(req.dataset).lock:       # 同一个数据集一次只跑一道题：案例库和图谱缓存不是为并发写的
        return run(req)


app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")
