"""全量实验：GA、不接大模型的基线、案例库、校准记录、主对比、噪声扰动、标注样本量曲线。

每个数据集一套结果，写在 results/full/<数据集>/ 下：每个阶段一个汇总 JSON，逐题记录写在
rows/<阶段>__<系统>.jsonl。逐题记录写完的题不会重跑，中途停下（预算、接口报错、断电）后用同样的
命令再跑一次就接着做；内容缓存保证同一个请求不会被重复计费。

不接大模型的阶段（ga、baseline、casebase）随时可以跑。接大模型的阶段（calib、main、noise、curve）
要加 --run-llm 才真实调用；不加就是干跑，只统计会发出多少条请求，用来估量，不写任何结果文件。
高峰时段（工作日 9:00-12:00、14:00-18:00）默认暂停发请求，等到空闲时段再继续；加 --allow-peak 才不暂停。
--tag 把结果写到 results/full/<数据集>-<tag>/，用来做流程测试，不碰正式结果。

系统一览（θ_ga 是 GA 在验证集上学到的先验权重；"未校准权重"指大模型分数进入价值函数的固定权重）：
  不接大模型   BFS、A*-hand（手工权重）、A*-GA、MCTS-hand、MCTS-GA（多个随机种子）
  接大模型     A*-GA+LLM        θ_ga + 未校准权重；判为不合法的组不展开
               A*-GA+LLM+CT     再加对比式检索：证据否定的组先筛掉、再与大模型判断交叉核对（只当筛子，权重 0）
               A*-GA+LLM+Cal    再加小样本校准（只用大模型分数）
               Hybrid           对比式检索 + 小样本校准
               MCTS-GA+LLM、MCTS-Hybrid   同上两套的 MCTS 版本
               A*-GA+LLM-soft   不剪枝、只打分，用来在测试集上量大模型判断的质量
留出模板实验（单独跑：--stage heldout，先干跑估量再决定加不加 --run-llm）
  两个数据集的问题都由模板生成，同一模板在训练和测试里都出现，对比检索的案例库实际上接近"按模板查金标关系链"。
  这组实验让检索打分时排除与当前问题同模板的案例，看检索证据对没见过的模板还有没有效。
  A*-GA+CT          只用检索筛、不问大模型（不花钱，任何时候都照常落盘）；"用全部案例"和"排除同模板"各跑一遍
  A*-GA+LLM+CT、Hybrid   只重跑"排除同模板"的版本；"用全部案例"的版本直接读主对比的逐题记录
  结果写在 results/full/<数据集>/heldout.json，逐题记录在 rows/heldout_<版本>__<系统>.jsonl
用法：python -I scripts/run_full.py --dataset medical --stage all [--run-llm] [--allow-peak] [...]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK：带重音字母的实体名会报错，traceback 的中文路径也会把输出弄乱
    _s.reconfigure(encoding="utf-8")

import argparse
import hashlib
import json
import statistics
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

from kgreason.calibration import FewShotCalibrator, collect_records
from kgreason.config import ARCHIVE_DIR, BUDGET_CAP_CNY, CACHE_PATH, ENV_PATH, RESULTS_DIR, load_env, now_bj
from kgreason.contrastive import ContrastiveRetriever
from kgreason.datasets import canonical_order, ensure_dir, load_dataset, split, take_stratified
from kgreason.evaluate import aggregate, run_one
from kgreason.features import HAND_THETA, LLM_WEIGHT_UNCALIBRATED
from kgreason.ga import run_ga
from kgreason.llm import BudgetExceeded, DeepSeekClient, LLMError, spent_so_far
from kgreason.llm_judge import JudgeFactory
from kgreason.pricing import is_peak

FULL_DIR = RESULTS_DIR / "full"
STAGES = ("ga", "baseline", "casebase", "calib", "main", "noise", "curve", "heldout")
LLM_STAGES = ("calib", "main", "noise", "curve", "heldout")
HELDOUT_SYSTEMS = ("A*-GA+CT", "A*-GA+LLM+CT", "Hybrid")
BUDGET = {"medical": 3000, "metaqa": 1000}      # 每题扩展节点上限，和冒烟测试一致
NOISE_SYSTEMS = ("A*-GA+LLM", "A*-GA+LLM+CT", "Hybrid")
ROW_KEEP = ("hops", "found", "correct", "answer", "path", "expanded", "generated", "redundant", "gold_expanded",
            "judge_stats", "llm_usage", "time_s")
USAGE_KEYS = ("api_calls", "cache_hits", "peek_hits", "api_requests", "calls_capped", "parse_fail_requests",
              "parse_fail_groups", "tokens_prompt_tokens", "tokens_cache_hit", "tokens_completion_tokens",
              "dry_run_prompts")


# ---------- 文件 ----------

def read_json(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    with path.open(encoding="utf-8") as f:       # 最后一行可能是中断时写了一半的，跳过
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def append_jsonl(path: Path, rows: list[dict], lock: threading.Lock) -> None:
    with lock:
        with path.open("a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")


def parse_numbers(s: str) -> list[float]:
    return [float(x) for x in s.split(",") if x.strip()]


def seed_of(qid: str, k: int) -> int:
    """MCTS 的随机种子只由题目编号和种子序号决定，和运行顺序无关。"""
    return (int(hashlib.sha256(qid.encode("utf-8")).hexdigest()[:8], 16) + 1000 * k) % (2 ** 31)


# ---------- 系统定义 ----------

def llm_systems(theta_ga: dict, cal, retriever, noise_p: float = 0.0) -> dict:
    unc = dict(theta_ga, llm=LLM_WEIGHT_UNCALIBRATED, contrast=0.0)
    hyb = dict(theta_ga, llm=cal.w_llm if cal is not None else 0.0, contrast=cal.w_ct if cal is not None else 0.0)
    return {
        "A*-GA+LLM": {"system": "A*", "theta": unc, "retriever": None, "calibrator": None, "prune": True, "noise_p": noise_p},
        "A*-GA+LLM+CT": {"system": "A*", "theta": unc, "retriever": retriever, "calibrator": None, "prune": True, "noise_p": noise_p},
        "A*-GA+LLM+Cal": {"system": "A*", "theta": hyb, "retriever": None, "calibrator": cal, "prune": True, "noise_p": noise_p},
        "Hybrid": {"system": "A*", "theta": hyb, "retriever": retriever, "calibrator": cal, "prune": True, "noise_p": noise_p},
        "MCTS-GA+LLM": {"system": "MCTS", "theta": unc, "retriever": None, "calibrator": None, "prune": True, "noise_p": noise_p},
        "MCTS-Hybrid": {"system": "MCTS", "theta": hyb, "retriever": retriever, "calibrator": cal, "prune": True, "noise_p": noise_p},
        "A*-GA+LLM-soft": {"system": "A*", "theta": unc, "retriever": None, "calibrator": None, "prune": False, "noise_p": noise_p},
    }


def baseline_systems(theta_ga: dict) -> dict:
    return {
        "BFS": {"system": "BFS", "theta": HAND_THETA},
        "A*-hand": {"system": "A*", "theta": HAND_THETA},
        "A*-GA": {"system": "A*", "theta": theta_ga},
        "MCTS-hand": {"system": "MCTS", "theta": HAND_THETA},
        "MCTS-GA": {"system": "MCTS", "theta": theta_ga},
    }


def calibrator_from_info(info: dict) -> FewShotCalibrator:
    cal = FewShotCalibrator()
    cal.mu_pos, cal.mu_neg = float(info["mu_pos"]), float(info["mu_neg"])
    cal.w_llm, cal.w_ct = float(info["w_llm"]), float(info["w_ct"])
    return cal


# ---------- 汇总 ----------

def usage_totals(rows: list[dict]) -> dict:
    tot: dict = {}
    for r in rows:
        for k, v in (r.get("llm_usage") or {}).items():
            if k in USAGE_KEYS:
                tot[k] = tot.get(k, 0) + v
    return tot


def by_hop(rows: list[dict]) -> dict:
    out = {}
    for h in sorted({r["hops"] for r in rows}):
        sub = [r for r in rows if r["hops"] == h]
        out[str(h)] = {"n": len(sub), "accuracy": sum(r["correct"] for r in sub) / len(sub),
                       "avg_expanded": sum(r["expanded"] for r in sub) / len(sub)}
    return out


def summarize(rows: list[dict], system: str) -> dict:
    agg = aggregate(rows)
    out = {"n_rows": agg["n"], "accuracy": agg["accuracy"], "avg_expanded": agg["avg_expanded"],
           "redundant_ratio": agg["redundant_ratio"], "not_found": agg["not_found"], "avg_time_s": agg["avg_time_s"],
           "by_hop": by_hop(rows) if rows else {}}
    if agg.get("judge"):
        out["judge"] = agg["judge"]
    if system == "MCTS" and rows:
        per_seed: dict = {}
        for r in rows:
            per_seed.setdefault(r["seed"], []).append(r["correct"])
        accs = [sum(v) / len(v) for v in per_seed.values()]
        out["n_seeds"] = len(accs)
        out["acc_mean"] = sum(accs) / len(accs)
        out["acc_std"] = statistics.stdev(accs) if len(accs) > 1 else 0.0
        out["acc_by_seed"] = accs
    usage = usage_totals(rows)
    if usage:
        out["llm_usage"] = usage
        if agg["n"]:
            out["requests_per_question"] = usage.get("api_requests", 0) / agg["n"]
    return out


def client_snapshot(client) -> dict:
    if client is None:
        return {}
    return {"n_api_calls": client.n_api_calls, "n_cache_hits": client.n_cache_hits,
            "n_errors_archived": client.n_errors_archived, "tokens": dict(client.tokens),
            "spent_cny": client.spent_cny, "spent_peak_cny": client.spent_peak_cny}


def client_delta(before: dict, after: dict) -> dict:
    if not before and not after:
        return {}
    return {"api_calls": after.get("n_api_calls", 0) - before.get("n_api_calls", 0),
            "cache_hits": after.get("n_cache_hits", 0) - before.get("n_cache_hits", 0),
            "errors": after.get("n_errors_archived", 0) - before.get("n_errors_archived", 0),
            "tokens": {k: after.get("tokens", {}).get(k, 0) - before.get("tokens", {}).get(k, 0)
                       for k in ("prompt", "cache_hit", "completion")},
            "cost_by_time_cny": round(after.get("spent_cny", 0.0) - before.get("spent_cny", 0.0), 8),
            "cost_all_peak_cny": round(after.get("spent_peak_cny", 0.0) - before.get("spent_peak_cny", 0.0), 8)}


def fmt(name: str, r: dict) -> str:
    s = r.get("summary")
    if not s:
        return f"  {name:14s} （没有结果）"
    acc = f"{s['acc_mean']:.3f}±{s['acc_std']:.3f}" if "acc_mean" in s else f"{s['accuracy']:.3f}"
    u = s.get("llm_usage", {})
    extra = ""
    if u:
        extra = (f" 实际调用={u.get('api_calls', 0)} 缓存={u.get('cache_hits', 0)} "
                 + (f"干跑请求={u.get('dry_run_prompts', 0)} " if u.get("dry_run_prompts") else "")
                 + f"解析失败组={u.get('parse_fail_groups', 0)}")
    st = r.get("stopped", {})
    flag = "" if not (st.get("budget") or st.get("error") or st.get("unexpected")) else f" 【提前停止：{st}】"
    pend = r.get("n_pending", 0)
    return (f"  {name:14s} acc={acc} 扩展={s['avg_expanded']:.1f} 未找到={s['not_found']} 行数={s['n_rows']}"
            f"{extra}{' 未完成=' + str(pend) if pend else ''} 用时={r.get('wall_s', 0)}s{flag}")


# ---------- 跑一个系统 ----------

def gate(args, halt: threading.Event, announced: list) -> None:
    """高峰时段默认不发请求，等到空闲时段。"""
    if args.allow_peak or args.dry_run or halt.is_set() or not is_peak(now_bj()):
        return
    if not announced:
        announced.append(True)
        print(f"  现在是高峰时段（{now_bj().strftime('%H:%M')}），暂停发请求，等空闲时段再继续", flush=True)
    while is_peak(now_bj()) and not halt.is_set():
        time.sleep(30)


def safe_name(s: str) -> str:
    """用作文件名：Windows 不允许 * 出现在文件名里。"""
    return s.replace("*", "star")


def row_key(qid: str, k: int | None) -> str:
    return qid + (f"#s{k}" if k is not None else "")


def slim(row: dict, q: dict, k: int | None) -> dict:
    out = {key: row.get(key) for key in ROW_KEEP}
    out["qid"] = q["id"]
    out["seed"] = k
    flagged = [j for j in row.get("judgments") or [] if j.get("flagged") or j.get("rescued")]
    out["flagged_judgments"] = flagged or None
    return out


def run_system(ctx: dict, args, client, halt: threading.Event, stage: str, name: str, spec: dict,
               questions: list[dict], n_seeds: int) -> dict:
    """跑一个系统。已经写了逐题记录的题跳过；接大模型的系统在干跑时不写文件。"""
    dry = args.dry_run and "prune" in spec          # 不接大模型的系统没有 prune 这一项，任何时候都照常落盘
    rows_file = ctx["rows_dir"] / f"{safe_name(stage)}__{safe_name(name)}.jsonl"
    done = {} if dry else {row_key(r["qid"], r.get("seed")): r for r in read_jsonl(rows_file)}
    jobs = []
    for q in questions:
        for k in (range(n_seeds) if spec["system"] == "MCTS" else (None,)):
            if row_key(q["id"], k) not in done:
                jobs.append((q, k))
    stopped = {"budget": False, "error": None, "unexpected": []}
    lock = threading.Lock()
    announced: list = []
    t0 = time.perf_counter()
    new_rows: list[dict] = []

    def work(job):
        q, k = job
        if halt.is_set():
            return None
        gate(args, halt, announced)
        factory = None
        if "prune" in spec or spec.get("use_llm") is False:   # use_llm=False 的系统不问大模型，但要判断器来做检索筛选
            factory = JudgeFactory(client, glossary=ctx["glossary"], retriever=spec["retriever"],
                                   calibrator=spec["calibrator"], prune=spec.get("prune", True),
                                   noise_p=spec.get("noise_p", 0.0), dry_run=dry, max_api_calls_per_question=args.cap,
                                   use_llm=spec.get("use_llm", True), heldout_template=spec.get("heldout_template", False))
        row = run_one(ctx["kg"], q, spec["system"], spec["theta"], ctx["rel_sim_fn"], factory,
                      max_expanded=ctx["budget"], mcts_iters=args.mcts_iters,
                      mcts_seed=seed_of(q["id"], k) if k is not None else 0)
        return slim(row, q, k)

    if jobs:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futures = [ex.submit(work, j) for j in jobs]
            for fut in as_completed(futures):
                try:
                    r = fut.result()
                except BudgetExceeded as exc:
                    stopped["budget"] = True
                    halt.set()
                    print("  预算护栏触发：", exc, flush=True)
                    continue
                except LLMError as exc:
                    stopped["error"] = f"{type(exc).__name__}: {exc}"
                    halt.set()
                    print("  接口报错，停止后面的请求：", exc, flush=True)
                    continue
                except Exception as exc:
                    stopped["unexpected"].append(f"{type(exc).__name__}: {exc}")
                    halt.set()
                    traceback.print_exc()
                    continue
                if r is None:
                    continue
                new_rows.append(r)
                if not dry:
                    append_jsonl(rows_file, [r], lock)
    rows = list(done.values()) + new_rows
    return {"summary": summarize(rows, spec["system"]) if rows else None, "n_before": len(done),
            "n_new": len(new_rows), "n_pending": len(jobs) - len(new_rows), "stopped": stopped, "dry": dry,
            "wall_s": round(time.perf_counter() - t0, 1),
            "rows_file": str(rows_file.relative_to(RESULTS_DIR)).replace("\\", "/"),
            "theta": spec["theta"]}


def get_retriever(ctx: dict, args) -> ContrastiveRetriever:
    """案例库只用训练划分建。重建是确定性的，几秒钟到几分钟，所以不存盘，每次现建。"""
    if ctx["retriever"] is None:
        t0 = time.perf_counter()
        ret = ContrastiveRetriever(ctx["kg"], list(ctx["kg"].relations), ctx["rel_sim_fn"])
        ctx["retriever_info"] = ret.collect(ctx["train"], ctx["theta_ga"], max_expanded=args.ga_budget)
        ctx["retriever"] = ret
        ctx["retriever_wall_s"] = round(time.perf_counter() - t0, 1)
    return ctx["retriever"]


# ---------- 各阶段 ----------

def stage_ga(ctx: dict, args, client, halt) -> None:
    params = {"pop_size": args.ga_pop, "generations": args.ga_gen, "seed": args.ga_seed,
              "budget": args.ga_budget, "n_val": len(ctx["val"])}
    old = read_json(ctx["out"] / "ga.json")
    if old and old.get("params") == params and not args.force:
        ctx["theta_ga"] = dict(old["theta"])
        print(f"  GA 已有结果且参数相同，直接沿用：fit {old['hand_fitness']:.2f} -> {old['best_fitness']:.2f}")
        return
    t0 = time.perf_counter()
    ga = run_ga(ctx["kg"], ctx["val"], ctx["rel_sim_fn"], pop_size=args.ga_pop, generations=args.ga_gen,
                seed=args.ga_seed, budget=args.ga_budget)
    ga.update({"params": params, "wall_s": round(time.perf_counter() - t0, 1),
               "finished_at_bjt": now_bj().isoformat(timespec="seconds")})
    write_json(ctx["out"] / "ga.json", ga)
    ctx["theta_ga"] = dict(ga["theta"])
    print(f"  GA：手工 fit={ga['hand_fitness']:.2f}（val acc {ga['hand_info']['accuracy']:.3f}）-> "
          f"最优 fit={ga['best_fitness']:.2f}（val acc {ga['best_info']['accuracy']:.3f}），用时 {ga['wall_s']} s")
    print("  θ_ga =", {k: round(v, 4) for k, v in ga["theta"].items()})


def stage_baseline(ctx: dict, args, client, halt) -> None:
    before = client_snapshot(client)
    systems = {}
    for name, spec in baseline_systems(ctx["theta_ga"]).items():
        n_seeds = args.mcts_seeds if spec["system"] == "MCTS" else 1
        r = run_system(ctx, args, client, halt, "baseline", name, spec, ctx["test"], n_seeds)
        systems[name] = r
        print(fmt(name, r), flush=True)
    if all(r["dry"] for r in systems.values()):
        return
    write_json(ctx["out"] / "baseline.json", {
        "dataset": ctx["ds"], "stage": "baseline", "budget": ctx["budget"], "mcts_iters": args.mcts_iters,
        "mcts_seeds": args.mcts_seeds, "n_test": len(ctx["test"]), "theta_hand": HAND_THETA, "theta_ga": ctx["theta_ga"],
        "systems": systems, "llm": client_delta(before, client_snapshot(client)),
        "finished_at_bjt": now_bj().isoformat(timespec="seconds")})


def stage_casebase(ctx: dict, args, client, halt) -> None:
    ret = get_retriever(ctx, args)
    print(f"  案例库：{ctx['retriever_info']}，重建用时 {ctx['retriever_wall_s']} s")
    write_json(ctx["out"] / "casebase.json", {
        "dataset": ctx["ds"], "stage": "casebase", "theta_ga": ctx["theta_ga"], "info": ctx["retriever_info"],
        "built_at_bjt": now_bj().isoformat(timespec="seconds")})


def stage_calib(ctx: dict, args, client, halt) -> None:
    """在校准问题上跑不剪枝的 A*（大模型和检索都只给分、不干预），把每个候选组记成一条训练记录，再拟合校准器。"""
    before = client_snapshot(client)
    cal_qs = subset(ctx["train"], min(args.calib_n, len(ctx["train"])))
    order = canonical_order(cal_qs)                  # 嵌套子集按这个顺序取前 n 个
    theta = dict(ctx["theta_ga"], llm=LLM_WEIGHT_UNCALIBRATED, contrast=0.0)
    retriever = get_retriever(ctx, args)
    rec_path = ctx["out"] / "calibration_records.jsonl"
    done = {} if args.dry_run else {r["qid"]: r for r in read_jsonl(rec_path)}
    jobs = [q for q in order if q["id"] not in done]
    lock = threading.Lock()
    announced: list = []
    stopped = {"budget": False, "error": None, "unexpected": []}
    new: list[dict] = []
    t0 = time.perf_counter()

    def work(q: dict) -> dict:
        if halt.is_set():
            return None
        gate(args, halt, announced)
        factory = JudgeFactory(client, glossary=ctx["glossary"], retriever=retriever, prune=False,
                               prefilter=False, crosscheck=False, dry_run=args.dry_run,
                               max_api_calls_per_question=args.cap)
        judge = factory(q)
        records = collect_records(ctx["kg"], [q], theta, ctx["rel_sim_fn"], lambda _q: judge, max_expanded=args.ga_budget)
        usage = {k: v for k, v in judge.counters.items() if k in USAGE_KEYS}
        return {"qid": q["id"], "hops": q["hops"], "records": records, "llm_usage": usage}

    if jobs:
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futures = [ex.submit(work, q) for q in jobs]
            for fut in as_completed(futures):
                try:
                    r = fut.result()
                except BudgetExceeded as exc:
                    stopped["budget"] = True
                    halt.set()
                    print("  预算护栏触发：", exc, flush=True)
                    continue
                except LLMError as exc:
                    stopped["error"] = f"{type(exc).__name__}: {exc}"
                    halt.set()
                    print("  接口报错，停止后面的请求：", exc, flush=True)
                    continue
                except Exception as exc:
                    stopped["unexpected"].append(f"{type(exc).__name__}: {exc}")
                    halt.set()
                    traceback.print_exc()
                    continue
                if r is None:
                    continue
                new.append(r)
                if not args.dry_run:
                    append_jsonl(rec_path, [r], lock)
    items = list(done.values()) + new
    usage = {}
    for it in items:
        for k, v in it["llm_usage"].items():
            usage[k] = usage.get(k, 0) + v
    n_records = sum(len(it["records"]) for it in items)
    n_with_llm = sum(1 for it in items for r in it["records"] if r.get("s_llm") is not None)
    print(f"  校准问题 {len(order)} 道（已完成 {len(items)}，待做 {len(jobs) - len(new)}）；记录 {n_records} 条，"
          f"其中带大模型分数的 {n_with_llm} 条；{usage}", flush=True)
    if args.dry_run:
        return

    sizes = sorted({min(args.calib_n, len(cal_qs)), *(int(x) for x in parse_numbers(args.curve_sizes))})
    fits = {}
    for n in sizes:
        ids = {q["id"] for q in canonical_order(cal_qs)[:n]}
        recs = [r for it in items if it["qid"] in ids for r in it["records"]]
        cal = FewShotCalibrator()
        fits[str(n)] = dict(cal.fit(recs, n_questions=len(ids)), n_questions=len(ids), n_records=len(recs))
        print(f"  校准器 n={n}：μ+={fits[str(n)]['mu_pos']:.3f} μ-={fits[str(n)]['mu_neg']:.3f} "
              f"w_llm={fits[str(n)]['w_llm']:.3f} w_ct={fits[str(n)]['w_ct']:.3f} 正例率={fits[str(n)]['pos_rate']:.3f}")
    complete = len(jobs) - len(new) == 0
    write_json(ctx["out"] / ("calibration.json" if complete else "calibration_partial.json"), {
        "dataset": ctx["ds"], "stage": "calib", "complete": complete, "calib_n": min(args.calib_n, len(cal_qs)),
        "calib_questions": [q["id"] for q in order], "theta_for_collection": theta, "max_expanded": args.ga_budget,
        "n_records": n_records, "n_with_llm": n_with_llm, "fits": fits, "llm": client_delta(before, client_snapshot(client)),
        "stopped": stopped, "wall_s": round(time.perf_counter() - t0, 1),
        "finished_at_bjt": now_bj().isoformat(timespec="seconds")})


def load_calibration(ctx: dict) -> dict | None:
    path = ctx["out"] / "calibration.json"
    if not path.is_file():
        return None
    cal = read_json(path)
    if not cal.get("complete"):
        return None
    return cal


def main_calibrator(ctx: dict):
    """主对比用的校准器：用全部校准问题拟合的那一个。"""
    cal = load_calibration(ctx)
    if cal is None:
        return None, None
    n = str(cal["calib_n"])
    return calibrator_from_info(cal["fits"][n]), cal["fits"][n]


def subset(questions: list[dict], n: int) -> list[dict]:
    """按跳数尽量均分地取 n 题；某个跳数不够时，从其余题目里按规范随机顺序补齐。"""
    if not n:
        return questions
    picked = take_stratified(questions, n)
    if len(picked) < n:
        chosen = {q["id"] for q in picked}
        for q in canonical_order(questions):
            if len(picked) >= n:
                break
            if q["id"] not in chosen:
                picked.append(q)
    return picked


def stage_main(ctx: dict, args, client, halt) -> None:
    before = client_snapshot(client)
    cal, cal_info = main_calibrator(ctx)
    if not args.dry_run and cal is None:
        raise SystemExit("没有完整的 calibration.json：先跑 --stage calib --run-llm")
    test_q = subset(ctx["test"], args.test_n)
    systems = {}
    for name, spec in llm_systems(ctx["theta_ga"], cal, get_retriever(ctx, args)).items():
        n_seeds = args.llm_mcts_seeds if spec["system"] == "MCTS" else 1
        r = run_system(ctx, args, client, halt, "main", name, spec, test_q, n_seeds)
        systems[name] = r
        print(fmt(name, r), flush=True)
        if halt.is_set():
            break
    if args.dry_run:
        return
    write_json(ctx["out"] / "main.json", {
        "dataset": ctx["ds"], "stage": "main", "budget": ctx["budget"], "cap_per_question": args.cap,
        "mcts_iters": args.mcts_iters, "llm_mcts_seeds": args.llm_mcts_seeds, "n_test": len(test_q),
        "theta_ga": ctx["theta_ga"], "llm_weight_uncalibrated": LLM_WEIGHT_UNCALIBRATED, "calibrator": cal_info,
        "systems": systems, "llm": client_delta(before, client_snapshot(client)),
        "finished_at_bjt": now_bj().isoformat(timespec="seconds")})


def stage_noise(ctx: dict, args, client, halt) -> None:
    """噪声扰动：按固定种子随机翻转大模型的判断，比较各系统的稳健性。"""
    before = client_snapshot(client)
    cal, cal_info = main_calibrator(ctx)
    if not args.dry_run and cal is None:
        raise SystemExit("没有完整的 calibration.json：先跑 --stage calib --run-llm")
    qs = subset(ctx["test"], args.noise_n)
    noise_systems = [s for s in args.noise_systems.split(",") if s] if args.noise_systems else list(NOISE_SYSTEMS)
    result = {}
    for p in parse_numbers(args.noise_p):
        result[str(p)] = {}
        for name in noise_systems:
            spec = llm_systems(ctx["theta_ga"], cal, get_retriever(ctx, args), noise_p=p)[name]
            r = run_system(ctx, args, client, halt, f"noise_p{p}", name, spec, qs, 1)
            result[str(p)][name] = r
            print(f"  [p={p}]" + fmt(name, r)[2:], flush=True)
            if halt.is_set():
                break
        if halt.is_set():
            break
    if args.dry_run:
        return
    write_json(ctx["out"] / "noise.json", {
        "dataset": ctx["ds"], "stage": "noise", "budget": ctx["budget"], "cap_per_question": args.cap,
        "noise_p": parse_numbers(args.noise_p), "n_questions": len(qs), "calibrator": cal_info,
        "systems": result, "llm": client_delta(before, client_snapshot(client)),
        "finished_at_bjt": now_bj().isoformat(timespec="seconds")})


def stage_curve(ctx: dict, args, client, halt) -> None:
    """标注样本量曲线：校准器只用前 n 道校准问题的记录拟合，再看完整混合系统在测试集上的表现。"""
    before = client_snapshot(client)
    cal = load_calibration(ctx)
    if not args.dry_run and cal is None:
        raise SystemExit("没有完整的 calibration.json：先跑 --stage calib --run-llm")
    qs = subset(ctx["test"], args.curve_n)
    retriever = get_retriever(ctx, args)
    result = {}
    for n in sorted(int(x) for x in parse_numbers(args.curve_sizes)):
        if not args.dry_run and str(n) not in cal["fits"]:
            raise SystemExit(f"calibration.json 里没有 n={n} 的校准器")
        cal_n = calibrator_from_info(cal["fits"][str(n)]) if cal else None
        spec = llm_systems(ctx["theta_ga"], cal_n, retriever)["Hybrid"]
        r = run_system(ctx, args, client, halt, f"curve_n{n}", "Hybrid", spec, qs, 1)
        result[str(n)] = r
        print(f"  [n={n}]" + fmt("Hybrid", r)[2:], flush=True)
        if halt.is_set():
            break
    if args.dry_run:
        return
    write_json(ctx["out"] / "curve.json", {
        "dataset": ctx["ds"], "stage": "curve", "budget": ctx["budget"], "cap_per_question": args.cap,
        "sizes": sorted(int(x) for x in parse_numbers(args.curve_sizes)), "n_questions": len(qs),
        "fits": {k: cal["fits"][k] for k in cal["fits"]} if cal else None,
        "systems": result, "llm": client_delta(before, client_snapshot(client)),
        "finished_at_bjt": now_bj().isoformat(timespec="seconds")})


def stage_heldout(ctx: dict, args, client, halt) -> None:
    """留出模板实验：对比检索打分时排除与当前问题同模板的案例（见文件开头的说明）。"""
    before = client_snapshot(client)
    cal, cal_info = main_calibrator(ctx)
    if not args.dry_run and cal is None:
        raise SystemExit("没有完整的 calibration.json：先跑 --stage calib --run-llm")
    retriever = get_retriever(ctx, args)
    test_q = subset(ctx["test"], args.test_n)
    unc = dict(ctx["theta_ga"], llm=LLM_WEIGHT_UNCALIBRATED, contrast=0.0)
    hyb = dict(ctx["theta_ga"], llm=cal.w_llm if cal is not None else 0.0, contrast=cal.w_ct if cal is not None else 0.0)
    base = {
        "A*-GA+CT": {"system": "A*", "theta": dict(ctx["theta_ga"]), "retriever": retriever, "calibrator": None, "use_llm": False},
        "A*-GA+LLM+CT": {"system": "A*", "theta": unc, "retriever": retriever, "calibrator": None, "prune": True},
        "Hybrid": {"system": "A*", "theta": hyb, "retriever": retriever, "calibrator": cal, "prune": True},
    }
    result = {}
    for name in HELDOUT_SYSTEMS:
        result[name] = {}
        for variant in ("normal", "heldout"):
            if variant == "normal" and name != "A*-GA+CT":
                # 主对比里已经有同样的系统（用全部案例），直接读它的逐题记录，不重跑
                rows_file = ctx["rows_dir"] / f"main__{safe_name(name)}.jsonl"
                rows = read_jsonl(rows_file)
                if len(rows) != len(test_q):
                    raise SystemExit(f"{rows_file} 有 {len(rows)} 条记录，测试集有 {len(test_q)} 题，对不上：先跑 --stage main")
                result[name][variant] = {
                    "summary": summarize(rows, "A*"), "n_before": len(rows), "n_new": 0, "n_pending": 0,
                    "stopped": {"budget": False, "error": None, "unexpected": []}, "dry": False, "wall_s": 0.0,
                    "rows_file": str(rows_file.relative_to(RESULTS_DIR)).replace("\\", "/"), "theta": base[name]["theta"],
                    "reused_from": "main"}
                print(f"  [{variant}]" + fmt(name, result[name][variant])[2:] + "（沿用主对比的记录）", flush=True)
                continue
            spec = dict(base[name], heldout_template=(variant == "heldout"))
            r = run_system(ctx, args, client, halt, f"heldout_{variant}", name, spec, test_q, 1)
            result[name][variant] = r
            print(f"  [{variant}]" + fmt(name, r)[2:], flush=True)
            if halt.is_set():
                break
        if halt.is_set():
            break
    if args.dry_run:
        return
    write_json(ctx["out"] / "heldout.json", {
        "dataset": ctx["ds"], "stage": "heldout", "budget": ctx["budget"], "cap_per_question": args.cap, "n_test": len(test_q),
        "calibrator": cal_info, "systems": result, "llm": client_delta(before, client_snapshot(client)),
        "finished_at_bjt": now_bj().isoformat(timespec="seconds")})


STAGE_FN = {"ga": stage_ga, "baseline": stage_baseline, "casebase": stage_casebase, "calib": stage_calib,
            "main": stage_main, "noise": stage_noise, "curve": stage_curve, "heldout": stage_heldout}


# ---------- 入口 ----------

def main() -> None:
    ap = argparse.ArgumentParser(description="全量实验")
    ap.add_argument("--dataset", required=True, choices=sorted(BUDGET))
    ap.add_argument("--stage", default="all", help=f"逗号分隔：{', '.join(STAGES)} 或 all")
    ap.add_argument("--run-llm", action="store_true", help="接大模型的阶段真实调用；不加就是干跑")
    ap.add_argument("--allow-peak", action="store_true", help="高峰时段也照常发请求（价格减半的时段才是默认）")
    ap.add_argument("--tag", default="", help="结果写到 results/full/<数据集>-<tag>/（流程测试用）")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--cap", type=int, default=40, help="每题最多向大模型发多少条请求")
    ap.add_argument("--max-cost", type=float, default=BUDGET_CAP_CNY, help="这次运行最多花多少元（元）")
    ap.add_argument("--env", default=str(ENV_PATH))
    ap.add_argument("--run-id", default="", help="存档运行名的后缀，默认取开始时间")
    ap.add_argument("--force", action="store_true", help="GA 已有结果也重算")
    ap.add_argument("--limit", type=int, default=0, help="流程测试：每个跳数只取前 N 题（0 表示全部）")
    ap.add_argument("--ga-pop", type=int, default=16)
    ap.add_argument("--ga-gen", type=int, default=20)
    ap.add_argument("--ga-seed", type=int, default=7)
    ap.add_argument("--ga-budget", type=int, default=600, help="GA 适应度、案例库、校准记录采集用的扩展节点上限")
    ap.add_argument("--mcts-iters", type=int, default=100)
    ap.add_argument("--mcts-seeds", type=int, default=5, help="不接大模型的 MCTS 重复几个随机种子")
    ap.add_argument("--llm-mcts-seeds", type=int, default=1, help="接大模型的 MCTS 重复几个随机种子")
    ap.add_argument("--calib-n", type=int, default=40, help="校准问题数（主对比用的校准器）")
    ap.add_argument("--curve-sizes", default="5,10,20", help="标注样本量曲线的 n（主对比用的那个不重复跑）")
    ap.add_argument("--curve-n", type=int, default=0, help="曲线阶段在测试集的多少题上评（0 表示全部）")
    ap.add_argument("--noise-p", default="0.1,0.2,0.3", help="噪声扰动翻转概率")
    ap.add_argument("--noise-systems", default="", help="噪声实验跑哪些系统，留空用默认三个")
    ap.add_argument("--noise-n", type=int, default=0, help="噪声实验在测试集的多少题上跑（0 表示全部）")
    ap.add_argument("--test-n", type=int, default=0, help="主对比在测试集的多少题上跑（0 表示全部）")
    args = ap.parse_args()
    args.dry_run = not args.run_llm

    ds = args.dataset
    kg, questions, rel_sim_fn, glossary = load_dataset(ds)
    train, val, test = (split(questions, s) for s in ("train", "val", "test"))
    if args.limit:
        n_hops = len({q["hops"] for q in questions})
        train, val, test = (take_stratified(x, args.limit * n_hops) for x in (train, val, test))
    name = f"{ds}-{args.tag}" if args.tag else ds
    out = ensure_dir(FULL_DIR / name)
    ctx: dict = {"ds": ds, "out": out, "rows_dir": ensure_dir(out / "rows"), "kg": kg, "rel_sim_fn": rel_sim_fn,
                 "glossary": glossary, "train": train, "val": val, "test": test, "budget": BUDGET[ds],
                 "theta_ga": dict(HAND_THETA), "retriever": None, "retriever_info": None, "retriever_wall_s": None}
    stages = list(STAGES) if args.stage == "all" else [s.strip() for s in args.stage.split(",") if s.strip()]
    unknown = [s for s in stages if s not in STAGES]
    if unknown:
        raise SystemExit(f"不认识的阶段：{unknown}")
    ga = read_json(out / "ga.json")
    if ga is not None:                               # 后面的阶段一律用 GA 的结果，不管这次跑不跑 ga
        ctx["theta_ga"] = dict(ga["theta"])
    elif "ga" not in stages:
        raise SystemExit(f"{out / 'ga.json'} 不存在：先跑 --stage ga")
    print(f"{ds}：train {len(train)} / val {len(val)} / test {len(test)}；扩展预算 {BUDGET[ds]}；"
          f"{'干跑（不发请求）' if args.dry_run else '真实调用'}；结果目录 {out}")

    client = None
    halt = threading.Event()
    if not args.dry_run and any(s in LLM_STAGES for s in stages):
        spent_before = spent_so_far(ARCHIVE_DIR)[0]
        run_id = args.run_id or now_bj().strftime("%m%d-%H%M")
        client = DeepSeekClient(load_env(args.env), run_name=f"full_{ds}_{run_id}", archive_dir=ARCHIVE_DIR,
                                cache_path=CACHE_PATH, budget_cap_cny=min(BUDGET_CAP_CNY, spent_before + args.max_cost),
                                max_concurrency=args.workers)
        print(f"开始前累计已用 {spent_before:.4f} 元；这次最多再用 {args.max_cost} 元；项目总预算 {BUDGET_CAP_CNY} 元；"
              f"运行名 {client.run_name}")
    try:
        for s in stages:
            if halt.is_set():
                print(f"==== {s}：前面已经停了，跳过 ====")
                continue
            print(f"==== {ds} / {s} ====", flush=True)
            STAGE_FN[s](ctx, args, client, halt)
    finally:
        if client is not None:
            summ = client.summary()
            client.close()
            print(f"本次运行：真实调用 {summ['n_api_calls']} 次，缓存答掉 {summ['n_cache_hits']} 次，"
                  f"输入 {summ['tokens']['prompt']} tokens，输出 {summ['tokens']['completion']} tokens，"
                  f"花费 {summ['cost_this_run_by_time_cny']:.4f} 元，累计 "
                  f"{summ['spent_before_run_by_time_cny'] + summ['cost_this_run_by_time_cny']:.4f} / {BUDGET_CAP_CNY} 元")


if __name__ == "__main__":
    main()
