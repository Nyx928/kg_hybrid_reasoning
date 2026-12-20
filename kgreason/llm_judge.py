"""大模型语义引导：对"候选动作组"做合法性判断和打分。

大模型不回答问题本身，只在搜索展开某个节点时，对它的候选动作组（关系 + 方向）逐组给出
"合法 / 不合法"和一个 0-100 的分数。不合法的组不生成子节点。

提示词的固定部分（任务说明、关系释义）放在最前面，问题、路径和候选放在后面，
这样大量请求可以命中服务商的上下文缓存。

可选的两个抑制模块（都不调用大模型）：
  对比检索  retriever.score(...) 给出检索证据支持度；支持度很低的组先筛掉不问大模型，
            大模型的判断与证据冲突时打上"疑似幻觉"标记：放行了证据否定的组就降权，
            否定了证据支持的组就保留下来。
  噪声扰动  noise_p > 0 时按固定种子随机翻转大模型的判断，只用于鲁棒性实验。

两个只在做对照实验时打开的开关（默认都关）：
  use_llm=False        不问大模型，只用检索证据筛（"只靠检索筛选"的对照系统）
  heldout_template     对比检索打分时排除和当前问题同模板的案例（留出模板实验）

计数全部按题统计，存在 counters 里。token 和延迟只统计真实发到接口的调用，由内容缓存直接答掉的请求只计入 cache_hits。
每个状态的判断结果按（已走实体序列, 已走步骤）记住。MCTS 的模拟阶段只查缓存，查不到的状态留下的是"没有大模型信息"
的记录；这个状态之后被真正展开时，会重新判断一次、向大模型发请求，不会沿用模拟阶段的空记录。
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from typing import Callable

import numpy as np

from .features import QuestionContext, Verdict
from .graph import Group
from .pricing import cached_tokens
from .search import State

DIR_TEXT = {"+": "正向", "-": "逆向"}

INSTRUCTION = """你在协助一个知识图谱上的路径搜索系统。你的任务只是判断：沿着某条关系再走一步，对回答当前问题是否有帮助。你不要回答问题本身，也不要解释。

输入给出：问题、起点实体、已经走过的路径、若干候选动作组。每个候选动作组由"方向 + 关系"标识，并列出沿这条关系能到达的几个实体作为示例。"正向"表示沿关系从头实体走到尾实体，"逆向"表示反过来走。

判断时结合两点：问题的语义还需要哪一类信息；已经走过的路径已经覆盖了哪些信息。有助于回答问题的记为"合法"，无关或走偏的记为"不合法"。

输出格式：每个候选一行，依次写编号、"合法"或"不合法"、0 到 100 的整数分数（你对这一步有助于回答问题的把握）。除这些行以外不要输出任何内容。

关系释义：
{glossary}"""


def _fence_free(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    return t.strip()


def _line_verdict(rest: str) -> tuple[bool, float] | None:
    low = rest.lower()
    if "不合法" in rest or "illegal" in low or re.search(r"\bno\b", low):
        legal = False
    elif "合法" in rest or "legal" in low or re.search(r"\byes\b", low):
        legal = True
    else:
        return None
    cleaned = rest.replace("不合法", "").replace("合法", "")
    nums = re.findall(r"\d{1,3}", cleaned)
    score = int(nums[-1]) / 100.0 if nums else (0.75 if legal else 0.25)
    return legal, max(0.0, min(1.0, score))


def parse_verdicts(content: str, n: int) -> list[tuple[bool, float] | None]:
    """把模型输出解析成 n 个 (合法, 分数)。解析不出来的位置留 None。"""
    text = _fence_free(content)
    out: list[tuple[bool, float] | None] = [None] * n
    try:  # 模型偶尔会输出 JSON 而不是逐行文本，兜一下
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, list) and data:
        items = data
    elif isinstance(data, dict):
        items = list(data.values())
    else:
        items = None
    if items and len(items) >= n and all(isinstance(it, dict) for it in items[:n]):
        for i, it in enumerate(items[:n]):
            legal = it.get("legal", it.get("合法", it.get("approve")))
            sc = it.get("score", it.get("分数"))
            if legal is None:
                continue
            if isinstance(legal, str):
                legal = "不" not in legal and legal.strip().lower() not in ("false", "no", "illegal")
            legal = bool(legal)
            sc = float(sc) if sc is not None else (0.75 if legal else 0.25)
            sc = sc / 100.0 if sc > 1.0 else sc
            out[i] = (legal, max(0.0, min(1.0, sc)))
        return out
    for line in re.split(r"[\n；;]+", text):
        m = re.match(r"^\s*[\(\[（]?(\d{1,2})[\)\]）]?\s*[\.\、:：]?\s*(.*)$", line)
        if not m:
            continue
        idx = int(m.group(1)) - 1
        if 0 <= idx < n and out[idx] is None:
            v = _line_verdict(m.group(2))
            if v is not None:
                out[idx] = v
    return out


def format_path(question: dict, state: State) -> str:
    parts = [state.ents[0]]
    for (rel, d), ent in zip(state.steps, state.ents[1:]):
        parts.append(f"→[{DIR_TEXT[d]} {rel}] {ent}")
    return " ".join(parts)


def build_messages(glossary: str, question: dict, state: State, groups: list[Group],
                   examples: dict[Group, list[str]], sizes: dict[Group, int]) -> list[dict[str, str]]:
    lines = [
        f"问题：{question['text']}",
        f"起点：{state.ents[0]}",
        f"已走路径：{format_path(question, state)}",
        "候选动作组：",
    ]
    for i, g in enumerate(groups, 1):
        ex = examples[g]
        more = f" 等共 {sizes[g]} 个" if sizes[g] > len(ex) else ""
        lines.append(f"{i}. {DIR_TEXT[g[1]]} {g[0]}（示例：{'、'.join(ex)}{more}）")
    return [
        {"role": "system", "content": INSTRUCTION.format(glossary=glossary)},
        {"role": "user", "content": "\n".join(lines)},
    ]


class JudgeFactory:
    """为每个问题造一个判断器。共享客户端、提示词和各种开关。"""

    def __init__(
        self,
        client,
        *,
        glossary: str,
        max_examples: int = 3,
        max_api_calls_per_question: int = 40,
        retriever=None,
        tau_low: float = 0.2,
        tau_high: float = 0.8,
        prefilter: bool = True,
        crosscheck: bool = True,
        noise_p: float = 0.0,
        prune: bool = True,
        calibrator=None,
        dry_run: bool = False,
        use_llm: bool = True,
        heldout_template: bool = False,
    ) -> None:
        self.client = client
        self.glossary = glossary
        self.max_examples = max_examples
        self.max_api_calls_per_question = max_api_calls_per_question
        self.retriever = retriever
        self.tau_low = tau_low
        self.tau_high = tau_high
        self.prefilter = prefilter
        self.crosscheck = crosscheck
        self.noise_p = noise_p
        self.prune = prune              # False 时大模型只给分，不拦掉任何候选组
        self.calibrator = calibrator    # 有校准器时，先对大模型分数做均值校准
        self.dry_run = dry_run
        self.use_llm = use_llm                      # False 时不问大模型，只用检索证据筛
        self.heldout_template = heldout_template    # True 时对比检索排除同模板案例
        self.dry_run_prompts: list[list[dict[str, str]]] = []
        self.token_chars = Counter()   # dry_run 时累计提示词字符数，用来估 token

    def __call__(self, question: dict) -> "QuestionJudge":
        return QuestionJudge(self, question)


class QuestionJudge:
    def __init__(self, factory: JudgeFactory, question: dict) -> None:
        self.f = factory
        self.q = question
        # 每个状态记 (判断结果, 是否已在可以发请求的情形下判断过)。第二项为 False 的只可能来自模拟阶段的缓存未命中
        self.memo: dict[tuple, tuple[dict[Group, Verdict], bool]] = {}
        self.counters: Counter = Counter()
        seed = int(hashlib.sha256(f"{question['id']}|{factory.noise_p}".encode("utf-8")).hexdigest()[:12], 16)
        self.rng = np.random.default_rng(seed)

    # ---------- 对外接口 ----------

    def judge(self, state: State, groups: dict[Group, list[str]], allow_api: bool) -> dict[Group, Verdict]:
        key = (state.ents, state.steps)
        hit = self.memo.get(key)
        if hit is not None and (hit[1] or not allow_api):
            self.counters["memo_hits"] += 1
            return hit[0]
        v, asked = self._judge(state, groups, allow_api)
        self.memo[key] = (v, asked)
        self.counters["groups_judged"] += len(groups)
        return v

    # ---------- 内部流程 ----------

    def _judge(self, state: State, groups: dict[Group, list[str]], allow_api: bool) -> tuple[dict[Group, Verdict], bool]:
        """返回 (每个候选组的判断, 是否已在可以发请求的情形下判断过)。"""
        verdicts = {g: Verdict() for g in groups}
        keys = list(groups)
        asked = True          # 至多一个候选组时没有可问的，也算判断过

        # 1) 检索证据
        contrast: dict[Group, float | None] = {g: None for g in keys}
        if self.f.retriever is not None:
            contrast = self.f.retriever.score(self.q, state, keys, exclude_same_template=self.f.heldout_template)
            for g in keys:
                if contrast[g] is not None:
                    verdicts[g].contrast = float(contrast[g])
                    verdicts[g].has_contrast = True

        # 2) 证据筛掉支持度很低的组，不再问大模型
        to_ask = []
        for g in keys:
            v = verdicts[g]
            if self.f.prefilter and self.f.retriever is not None and v.has_contrast and v.contrast < self.f.tau_low:
                v.legal = False
                v.score = v.contrast
                v.source = "filtered"
            else:
                to_ask.append(g)
        if len(to_ask) <= 1:
            # 至多一个候选组时没有可选择的余地，不为它花请求
            for g in to_ask:
                verdicts[g].source = "none"
            self.counters["groups_skipped_single"] += len(to_ask)
            return verdicts, asked

        # 3) 大模型判断
        if to_ask and self.f.use_llm:               # use_llm=False：只用检索证据筛，不问大模型
            asked = self._ask(state, to_ask, groups, verdicts, allow_api)

        # 4) 与检索证据交叉核对
        if self.f.retriever is not None and self.f.crosscheck:
            for g in to_ask:
                v = verdicts[g]
                if not (v.has_llm and v.has_contrast):
                    continue
                if v.raw_legal and v.contrast < self.f.tau_low:
                    v.flagged = True                      # 放行了证据否定的组：标记并降权
                    v.score = min(v.score, v.contrast)
                elif (not v.raw_legal) and v.contrast > self.f.tau_high:
                    v.flagged = True                      # 否定了证据支持的组：标记并保留
                    v.rescued = True
                    v.legal = True
                    v.score = max(v.score, v.contrast)
        return verdicts, asked

    def _ask(self, state: State, to_ask: list[Group], groups: dict[Group, list[str]],
             verdicts: dict[Group, Verdict], allow_api: bool) -> bool:
        """向大模型问一次（allow_api=False 时只查内容缓存）。返回 False 表示因为不能发请求而没有问成。"""
        mentioned = set()
        text = self.q["text"]
        for g in to_ask:                                  # 问句里出现过的实体排在示例前面
            mentioned.update(o for o in groups[g] if o in text)
        examples = {g: sorted(groups[g], key=lambda o: (o not in mentioned, o))[: self.f.max_examples] for g in to_ask}
        sizes = {g: len(groups[g]) for g in to_ask}
        messages = build_messages(self.f.glossary, self.q, state, to_ask, examples, sizes)
        max_tokens = min(300, 10 * len(to_ask) + 24)

        content: str | None = None
        source = "none"
        if not self.f.dry_run and not allow_api:
            cached = self.f.client.peek(messages, max_tokens)
            if cached is not None:
                content, source = cached, "peek"
                self.counters["peek_hits"] += 1
        if content is None and allow_api:
            if self.counters["api_requests"] >= self.f.max_api_calls_per_question:
                self.counters["calls_capped"] += 1
            else:
                self.counters["api_requests"] += 1
                if self.f.dry_run:             # 干跑也按同样的上限计数，估出来的请求数才和真跑一致
                    self.f.dry_run_prompts.append(messages)
                    self.f.token_chars["prompt_chars"] += sum(len(m["content"]) for m in messages)
                    self.counters["dry_run_prompts"] += 1
                else:
                    res = self.f.client.chat(messages, max_tokens)   # 预算不够时抛 BudgetExceeded，由实验脚本处理
                    real = res.source == "api"
                    self.counters["api_calls" if real else "cache_hits"] += 1
                    if real:                  # 内容缓存答掉的请求不再计 token 和延迟（它的 usage 是原次调用的）
                        for k in ("prompt_tokens", "completion_tokens"):
                            self.counters["tokens_" + k] += int(res.usage.get(k, 0))
                        self.counters["tokens_cache_hit"] += cached_tokens(res.usage)
                        self.counters["latency_s"] += res.latency_s
                    content, source = res.content, res.source

        if content is None:
            self.counters["groups_unasked"] += len(to_ask)
            return allow_api                  # 只查缓存的情形（模拟阶段）没有查到：这次没有问成，返回 False
        parsed = parse_verdicts(content, len(to_ask))
        if any(pv is None for pv in parsed):
            self.counters["parse_fail_requests"] += 1
        for g, pv in zip(to_ask, parsed):
            v = verdicts[g]
            if pv is None:
                self.counters["parse_fail_groups"] += 1
                v.source = source
                continue
            legal, score = pv
            raw_score = score
            if self.f.calibrator is not None:
                score = self.f.calibrator.calibrate(score)
            if self.f.noise_p > 0 and self.rng.random() < self.f.noise_p:
                legal, score = not legal, 1.0 - score
                self.counters["noise_flips"] += 1
            v.legal, v.score, v.has_llm = (legal if self.f.prune else True), score, True
            v.raw_legal, v.raw_score, v.source = legal, raw_score, source
        return True
