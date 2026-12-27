"""生成论文：scripts/build_paper.py -> results/paper/课程论文.docx，以及“论文数字—结果文件”对照表
results/paper_number_map.md。

以课程模板为底（封面原样保留，只换题目、删掉“（模版格式）”），正文的排版约定见 scripts/paper_docx.py。
论文里的每一个数字都在写进正文的时候登记一次（章节、写法、数值、来源文件、字段），取自
results/paper_numbers.json（它由 scripts/paper_numbers.py 从结果文件汇总），少数直接读结果文件或存档汇总。
没有来源的数字不写进正文。
个人信息（姓名、学号、专业、Github 网址、提交日期）用 ［…］ 占位，由本人填写。
用法：python -I scripts/build_paper.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK
    _s.reconfigure(encoding="utf-8")

import json
import re

from kgreason.config import DATA_DIR, FIGURES_DIR, PROJECT_ROOT, RESULTS_DIR
from paper_docx import Writer, open_template

N = json.loads((RESULTS_DIR / "paper_numbers.json").read_text(encoding="utf-8"))
D = N["datasets"]
AUDIT = json.loads((RESULTS_DIR / "audit" / "all.json").read_text(encoding="utf-8"))["runs"]
PROV = json.loads((DATA_DIR / "metaqa_provenance.json").read_text(encoding="utf-8"))
TEMPLATE = PROJECT_ROOT.parent / "2 期末课程论文模版.docx"
OUT_DIR = RESULTS_DIR / "paper"
TITLE = "面向知识图谱多跳推理的混合推理路径搜索框架"
PS = ("0.1", "0.2", "0.3", "0.5")
STAGE_FILE = {"校准记录": "calibration.json", "主对比": "main.json", "噪声": "noise.json", "曲线": "curve.json", "留出模板": "heldout.json"}
# 这些字段在阶段汇总 JSON 里没有，是 scripts/paper_numbers.py 从逐题记录加总出来的
FROM_ROWS = {"judge", "counters", "calls_per_question_mean", "calls_per_question_max", "n_questions_capped"}

USAGE: list[tuple[str, str, str, str, str]] = []     # 对照表的行：(章节, 说明, 写法, 来源文件, 字段)
SECTION = [""]                                       # 当前章节，写正文前设置
BODY: list[str] = []                                 # 正文段落，用来数字数


# ---------- 取数和登记 ----------

def get(*keys):
    v = N
    for k in keys:
        v = v[k]
    return v


def safe(name: str) -> str:
    return name.replace("*", "star")                 # 逐题记录文件名里的 * 换成 star（Windows 文件名不能有 *）


def src(*keys) -> tuple[str, str]:
    """paper_numbers.json 里的一个位置对应哪个结果文件的哪个字段。"""
    ks = list(keys)
    if ks[0] == "api":                                # 账本：从存档重新汇总，audit/all.json 里按运行名分开记
        how = {"real_calls": "各运行的 sources.api 之和", "cost_by_time_cny": "各运行的 cost_cny.by_time_of_day 之和"}
        field = how.get(ks[1], "各运行的 " + ".".join(ks[1:]) + " 之和")
        return "results/audit/all.json", field
    if ks[0] == "data":
        return f"data/{ks[1]}/summary.json", ".".join(ks[2:])
    if ks[0] == "retrieval_root_gold":
        return "results/paper_numbers.json", ".".join(ks) + "（scripts/paper_numbers.py 在测试集起点处计算）"
    if ks[0] == "mcts_memo_diagnostic":
        return "results/full/mcts_memo_diagnostic.json", ".".join(ks[1:])
    ds, stage, rest = ks[1], ks[2], ks[3:]
    if stage in ("main_meta", "baseline_meta"):      # 阶段汇总文件顶层的配置项（预算、种子数、测试题数等）
        return f"results/full/{ds}/{stage[:-5]}.json", ".".join(rest) + "（顶层字段）"
    if stage in ("ga", "calibration", "casebase"):
        return f"results/full/{ds}/{stage}.json", ".".join(rest)
    if stage == "noise":                              # rest = (p, 系统名, 字段…)
        node, jp = D[ds]["noise"][rest[0]][rest[1]], f"systems.{rest[0]}.{rest[1]}"
        rows = f"results/full/{ds}/rows/noise_p{rest[0]}__{safe(rest[1])}.jsonl"
        field = ".".join(rest[2:])
    elif stage == "heldout":                          # rest = (系统名, 版本, 字段…)
        node, jp = D[ds]["heldout"][rest[0]][rest[1]], f"systems.{rest[0]}.{rest[1]}"
        rows = str(RESULTS_DIR / node.get("rows_file", "")).replace("\\", "/").split("kg_hybrid_reasoning/")[-1]
        field = ".".join(rest[2:])
    elif stage == "curve":                            # rest = (标注问题数 n, 字段…)
        node, jp = D[ds]["curve"][rest[0]], f"systems.{rest[0]}"
        rows = f"results/full/{ds}/rows/curve_n{rest[0]}__Hybrid.jsonl"
        field = ".".join(rest[1:])
    else:                                             # baseline / main：rest = (系统名, 字段…)
        node, jp = D[ds][stage][rest[0]], f"systems.{rest[0]}"
        rows = f"results/full/{ds}/rows/{stage}__{safe(rest[0])}.jsonl"
        field = ".".join(rest[1:])
    if field == "accuracy" and node.get("acc_std") is not None:
        field = "acc_mean"                            # 多种子的系统在汇总文件里记的是均值和标准差
    if field.split(".")[0] in FROM_ROWS:
        return rows, f"{jp}（逐题记录里的 judge_stats / llm_usage 加总）"
    return f"results/full/{ds}/{stage}.json", f"{jp}.summary.{field}"


AUTO_LABEL = {
    "accuracy": "准确率", "acc_std": "准确率的种子间标准差", "avg_expanded": "平均扩展节点数", "not_found": "未找到答案的题数",
    "avg_time_s": "平均用时", "redundant_ratio": "冗余扩展占比", "requests_per_question": "每题请求数",
    "api_calls": "真实调用数", "cache_hits": "内容缓存答掉的请求数", "noise_flips": "被翻转的判断数",
    "raw_deny_gold": "误杀数", "raw_approve_nongold": "误放数", "llm_groups_raw": "有大模型判断的组数",
    "filtered_groups": "检索筛掉的候选组数", "filtered_gold": "检索筛掉的金标组数", "flags": "疑伪幻觉标记数", "rescued": "证据保留数",
    "n_questions_capped": "撞到请求上限的题数", "n_records": "记录条数", "w_llm": "大模型分数融合权重", "w_ct": "检索支持度融合权重",
}


def note(text: str, file: str, field: str, what: str = "") -> str:
    if not what:
        leaf = field.replace("（从逐题记录加总）", "").split(".")[-1]
        what = AUTO_LABEL.get(leaf, leaf)
    USAGE.append((SECTION[0], what, text, file, field))
    return text


def num(*keys, fmt: str = "{:.3f}", what: str = "") -> str:
    f, jp = src(*keys)
    return note(fmt.format(get(*keys)), f, jp, what)


def pct(*keys, what: str = "") -> str:
    f, jp = src(*keys)
    return note(f"{get(*keys) * 100:.1f}%", f, jp, what)


def lit(value, file: str, field: str, what: str = "", fmt: str = "{}") -> str:
    """直接读结果文件得到的数。"""
    return note(fmt.format(value), file, field, what)


def ratio(a, b, what: str) -> str:
    """a ÷ b，写成“x.x 倍”。"""
    fa, ja = src(*a)
    fb, jb = src(*b)
    return note(f"{get(*a) / get(*b):.1f} 倍", fa, f"{ja} ÷ {jb}（后者在 {fb}）", what)


def delta(a, b, what: str) -> str:
    """a − b（准确率之差）。"""
    fa, ja = src(*a)
    fb, jb = src(*b)
    return note(f"{get(*a) - get(*b):.3f}", fa, f"{ja} − {jb}（后者在 {fb}）", what)


# 常用字段的简写
def acc(ds, stage, name, *pre) -> str:
    if stage == "heldout":                           # heldout 的键顺序是（系统名, 版本），和噪声的（p, 系统名）相反
        name, pre = pre[0], (name,)
    return num("datasets", ds, stage, *pre, name, "accuracy")


def acc_sd(ds, stage, name) -> str:
    return num("datasets", ds, stage, name, "accuracy") + " ± " + num("datasets", ds, stage, name, "acc_std")


def exp(ds, stage, name, *pre) -> str:
    return num("datasets", ds, stage, *pre, name, "avg_expanded", fmt="{:.1f}")


def nf(ds, stage, name, *pre) -> str:
    return num("datasets", ds, stage, *pre, name, "not_found", fmt="{:d}")


def req(ds, name) -> str:
    return num("datasets", ds, "main", name, "requests_per_question", fmt="{:.2f}", what="每题请求数")


def calls(ds, name) -> str:
    return num("datasets", ds, "main", name, "llm_usage", "api_calls", fmt="{:,}", what="真实调用数")


def jd(ds, name, key, what: str = "") -> str:
    return num("datasets", ds, "main", name, "judge", key, fmt="{:,}", what=what)


def flips(ds, p, name) -> str:
    return num("datasets", ds, "noise", p, name, "counters", "noise_flips", fmt="{:,}", what="被随机翻转的判断数")


def hop(ds, name, h) -> str:
    return num("datasets", ds, "main", name, "by_hop", h, "accuracy", what=f"{name} 在 {h} 跳题上的准确率")


def ga(ds, key) -> str:
    return num("datasets", ds, "ga", *key.split("."))


def fit(ds, n, key) -> str:
    return num("datasets", ds, "calibration", "fits", str(n), key)


def best_gen(ds) -> str:
    g = D[ds]["ga"]
    gen = next(h["gen"] for h in g["history"] if h["best"] >= g["best_fitness"] - 1e-9)
    return lit(gen, f"results/full/{ds}/ga.json", "history 里 best 第一次等于 best_fitness 的 gen", "GA 首次达到最优的代数")


def run_of(prefix: str) -> dict:
    return next(r for r in AUDIT if r["run"].startswith(prefix))


def stage_llm(ds: str, st: str) -> dict:
    return json.loads((RESULTS_DIR / "full" / ds / STAGE_FILE[st]).read_text(encoding="utf-8"))["llm"]


def dryrun_bound(ds: str) -> int:
    """干跑日志里各阶段请求数之和，是真实调用数的上界。"""
    text = (RESULTS_DIR / "full" / f"dryrun_{ds}.log").read_text(encoding="utf-8")
    return sum(int(x) for x in re.findall(r"干跑请求=(\d+)", text)) + \
        sum(int(x) for x in re.findall(r"'dry_run_prompts': (\d+)", text))


def old_records() -> str:
    """按候选边记录校准数据时，40 道校准问题的记录数（干跑）。这个数只在 git 历史里（提交 e7533b1）。"""
    return note("38,213", "git 历史：提交 e7533b1 的 results/full/dryrun_metaqa.log",
                "“记录 38213 条”（按候选边记录的旧实现，干跑）", "旧实现的校准记录数")


# ---------- 写正文 ----------

def build() -> tuple[Writer, list[str]]:
    doc, anchor = open_template(TEMPLATE, TITLE)
    w = Writer(doc, anchor)
    notes: list[str] = []

    def P(text: str) -> None:
        BODY.append(text)
        w.p(text)

    w.title(TITLE)
    w.authors("［姓名］（王美华，通讯作者，wangmeihua@scau.edu.cn）")

    # ---------------- 摘要 ----------------
    SECTION[0] = "摘要"
    w.abstract_label("摘 要")
    P(
        "本文实现了一个面向知识图谱多跳问答的混合推理框架，把 A* 型最佳优先搜索和蒙特卡洛树搜索两套启发式搜索内核、"
        "用遗传算法优化的启发函数、只做合法性判断的大模型语义引导接在一起，并加入对比式检索和小样本特征校准两个模块来抑制大模型的误判。"
        "大模型不回答问题本身，只在搜索展开节点时对候选动作组给出“合法 / 不合法”的判断和分数，通过 DeepSeek 在线 API 调用。"
        "实验在自建医疗小图谱和公开数据集 MetaQA 上进行。遗传算法把验证集准确率从 " + ga("medical", "hand_info.accuracy")
        + " 提高到 " + ga("medical", "best_info.accuracy") + "（医疗）、从 " + ga("metaqa", "hand_info.accuracy") + " 提高到 "
        + ga("metaqa", "best_info.accuracy") + "（MetaQA）；接入大模型后，测试集准确率分别从 " + acc("medical", "baseline", "A*-GA")
        + " 提高到 " + acc("medical", "main", "A*-GA+LLM") + "、从 " + acc("metaqa", "baseline", "A*-GA") + " 提高到 "
        + acc("metaqa", "main", "A*-GA+LLM") + "，平均扩展节点数从 " + exp("medical", "baseline", "A*-GA") + " 降到 "
        + exp("medical", "main", "A*-GA+LLM") + "、从 " + exp("metaqa", "baseline", "A*-GA") + " 降到 " + exp("metaqa", "main", "A*-GA+LLM")
        + "。把大模型的判断按概率随机翻转时，只用大模型剪枝的系统在翻转概率 0.5 下降到 " + acc("medical", "noise", "A*-GA+LLM", "0.5")
        + " 和 " + acc("metaqa", "noise", "A*-GA+LLM", "0.5") + "，带检索筛选的混合系统仍有 " + acc("medical", "noise", "Hybrid", "0.5")
        + " 和 " + acc("metaqa", "noise", "Hybrid", "0.5") + "。检索证据也有代价：在 MetaQA 上它会在问大模型之前筛掉一部分金标组，"
        "使无噪声时的准确率从 " + acc("metaqa", "main", "A*-GA+LLM") + " 降到 " + acc("metaqa", "main", "Hybrid")
        + "；留出模板实验进一步说明，这些证据几乎全部来自同模板的案例。全部实验共 " + num("api", "real_calls", fmt="{:,}", what="真实调用总数")
        + " 次真实调用（含试跑 180 次），花费 " + num("api", "cost_by_time_cny", fmt="{:.2f}", what="总费用（元）") + " 元。"
    )
    w.keywords("关键字：知识图谱问答；多跳推理；启发式搜索；遗传算法；大模型；幻觉抑制")

    # ---------------- 一 ----------------
    SECTION[0] = "一、背景与目标"
    w.h1("一、背景与目标")
    P(
        "知识图谱多跳问答的任务是：给定一个自然语言问题，从主题实体出发在图谱上找到一条关系路径，路径终点的实体就是答案，"
        "中间经过的关系数叫跳数。这个问题可以看成图上的路径搜索：状态是当前走到哪个实体、已经走了哪些关系，动作是沿一条关系走到相邻实体，"
        "目标是走到满足问题约束的深度。搜索的难点在于分支因子。一个实体往往有几十上百个邻居，跳数每增加一跳，可达的实体数量就成倍增长，"
        "盲目搜索很快就会铺开。A* 这类启发式搜索[1]靠价值函数决定先走哪条路，价值函数好不好直接决定搜索要走多少冤枉路；"
        "蒙特卡洛树搜索（MCTS）[2]靠随机模拟来估计节点的前景，同样需要一个合理的先验。"
    )
    P(
        "本学期的几次课堂报告（都是小组作业）是这项工作的由来。知识表示与推理的报告用语义网络和产生式规则做了一个宿舍异常事件的规则推理系统，"
        "这是最初的知识表示基础。推理技术的报告在工业设备故障诊断上比较了归结演绎、贝叶斯网络和 D-S 证据理论三种方法，"
        "并尝试在推理过程中加启发式剪枝。知识图谱多跳推理的报告在自建医疗小图谱上实现了 BFS、A* 和 MCTS 三套搜索内核，"
        "用遗传算法调整启发函数的权重，但其中“大模型引导”的部分用的是按规则产生噪声的模拟器，并没有接入真实的大模型。"
        "小样本特征校准和低资源语言检索增强的两份报告分别提出了“先验加少量标注样本做校准”和“对比重排加事实校验来抑制幻觉”的思路，"
        "不过都只在受控仿真上做过验证。"
    )
    P(
        "把这些工作放在一起看，有一个问题一直没有用真实的大模型回答过：怎样把符号搜索的可靠性和大模型对自然语言的理解结合起来，"
        "并且在大模型给出错误引导的时候，推理过程仍然稳定？近几年的不少工作选择让大模型直接在图谱上逐步生成推理步，"
        "或者用检索增强生成来补足知识，幻觉问题也随之受到关注[3-6]。本文的做法不同：推理过程交给符号搜索，大模型只在搜索展开节点时做判断，"
        "判断错了由检索证据和校准来兜底。"
    )
    P(
        "本文的工作围绕这个问题展开：实现一个完整的混合推理框架，把模拟器换成通过在线 API 调用的真实大模型，并做成可运行的系统；"
        "在自建医疗小图谱和公开数据集 MetaQA 上量化框架里每一部分的作用，包括遗传算法优化、大模型语义引导、对比式检索、小样本校准"
        "各自对准确率和搜索效率的贡献；再用三组实验检验稳健性，分别是随机翻转大模型判断的噪声扰动、改变标注样本数量的校准曲线、"
        "排除同模板案例的留出模板实验。论文里的全部数字都由本机实际运行的代码产生，可以逐个追溯到结果文件。"
    )

    # ---------------- 二 ----------------
    w.h1("二、相关技术与工具准备")
    SECTION[0] = "二、相关技术与工具准备"
    w.h2("2.1 编程语言与环境")
    P(
        "实验在一台笔记本电脑上完成，处理器为 Intel Core Ultra 7 255HX，内存 16 GB，程序只用到 CPU。"
        "代码用 Python 3.12 编写，主要依赖 NumPy（向量运算）、httpx（调用在线接口）、FastAPI（演示系统后端）和 matplotlib（画图），"
        "版本固定在 requirements.txt 里。核心代码在 kgreason 包里，按功能分为图谱表示、搜索内核、特征与启发函数、遗传算法、"
        "大模型客户端与判断器、对比式检索、小样本校准、数据加载和评测几个模块，每个文件开头都有说明；"
        "实验脚本放在 scripts 目录下，每个阶段输出一个汇总 JSON 和逐题记录。"
    )
    w.h2("2.2 大模型接口")
    P(
        "大模型通过 DeepSeek 的在线 API 调用，接口是 OpenAI 兼容格式，模型为 deepseek-flash[7]。请求体固定 temperature=0，"
        "并显式关闭思考模式，因为推理过程产生的 token 按输出计费。客户端只允许访问 api.deepseek.com，并且要求域名解析到公网地址。"
        "每次请求和响应都原样追加到存档文件里（不保存 Authorization 头），存档是唯一的账本；内容相同的请求命中本地缓存后不再发送；"
        "限流和服务端错误按指数退避重试；预算护栏在发送前按最坏情况估算这一次请求的费用，累计到上限就停止发送。"
        "服务商按北京时间区分高峰和空闲时段，周一至周五 9 点到 12 点、14 点到 18 点的价格是其余时段的两倍，"
        "批量实验脚本默认在高峰时段暂停发请求。本文的全部实验都在空闲时段完成。"
    )
    w.h2("2.3 核心算法组件")
    P(
        "搜索内核有 BFS、A* 型最佳优先搜索[1]和 MCTS[2]三套，共用同一种状态和动作定义。启发函数是 8 个特征的线性组合，"
        "其中 6 个不依赖大模型的权重由遗传算法[8]在验证集上优化。大模型只在搜索展开节点时介入，对候选动作组给出判断。"
        "对比式检索用两个余弦相似度的乘积从带标注的历史问题里找可比案例，给每个候选组一个支持度。"
        "小样本校准先用正例、负例的均值把大模型分数拉开，再用带 L2 罚项的逻辑回归学习两个语义特征的权重。"
    )
    SECTION[0] = "二、2.4 数据集来源"
    w.h2("2.4 数据集来源")
    med, mq = N["data"]["medical"], N["data"]["metaqa"]
    n_tpl = lit(len(med["by_template"]), "data/medical/summary.json", "by_template 的键数", "医疗问题模板数")
    n_files = lit(sum(1 for f in PROV["files"] if f.get("git_blob_sha1_in_other_repos")), "data/metaqa_provenance.json",
                  "files 里带 git_blob_sha1_in_other_repos 的条数", "核对过 git blob 哈希的数据文件数")
    P(
        "自建医疗小图谱来自课程报告 3 的小组项目，是整理成教学用的小图谱：" + num("data", "medical", "kg", "n_entities", fmt="{:d}", what="实体数")
        + " 个实体、" + num("data", "medical", "kg", "n_triples", fmt="{:d}", what="三元组数") + " 条三元组、"
        + num("data", "medical", "kg", "n_relations", fmt="{:d}", what="关系数")
        + " 种关系，实体分疾病、症状、药物、检查、科室、病因 6 类。问题由 " + n_tpl
        + " 个模板实例化得到，模板规定了起点类型、金标关系链、答案类型和一到两种问句写法；实例化时只保留问句里恰好出现起点实体、"
        "并且没有出现答案的实例，共 " + num("data", "medical", "n_questions", fmt="{:d}", what="医疗问题总数") + " 道，2 到 4 跳，"
        "按模板分层切成 train / val / test = " + num("data", "medical", "by_split", "train", fmt="{:d}", what="医疗 train 题数") + " / "
        + num("data", "medical", "by_split", "val", fmt="{:d}", what="医疗 val 题数") + " / "
        + num("data", "medical", "by_split", "test", fmt="{:d}", what="医疗 test 题数")
        + "。医疗问题的路径约束是路径上不重复任何实体。"
    )
    hops = len(mq["per_hop"])
    P(
        "MetaQA[9]是电影领域的多跳问答基准，许可证为 CC BY 3.0。官方只在 Google Drive 上发布数据，本机访问不了，所以使用了第三方转存的副本："
        + n_files + " 个数据文件的大小和 git blob 哈希与多个公开仓库里的同名文件一致，许可证文本与官方仓库的一致，"
        "核对记录（data/metaqa_provenance.json）随代码一起发布。本文按跳数和问题类型分层抽样 "
        + num("data", "metaqa", "n_sampled_total", fmt="{:,}", what="MetaQA 抽样题数") + " 题，每个跳数 train / val / test = "
        + lit(mq["sample_sizes"]["train"], "data/metaqa/summary.json", "sample_sizes.train", "MetaQA 每个跳数的 train 题数") + " / "
        + lit(mq["sample_sizes"]["val"], "data/metaqa/summary.json", "sample_sizes.val", "MetaQA 每个跳数的 val 题数") + " / "
        + lit(mq["sample_sizes"]["test"], "data/metaqa/summary.json", "sample_sizes.test", "MetaQA 每个跳数的 test 题数")
        + "；由问题类型标签推出金标关系链，路径约束按官方答案的生成规则设为“不回到主题实体”。知识库共 "
        + num("data", "metaqa", "kb", "n_triples", fmt="{:,}", what="MetaQA 三元组数") + " 条三元组、"
        + num("data", "metaqa", "kb", "n_entities", fmt="{:,}", what="MetaQA 实体数") + " 个实体、"
        + num("data", "metaqa", "kb", "n_relations", fmt="{:d}", what="MetaQA 关系数") + " 种关系。两个数据集的概况见表 1。"
    )
    SECTION[0] = "表1"
    def cell(v, ds, what, fmt="{:,}") -> str:
        g = "kg" if ds == "medical" else "kb"
        key = {"实体数": f"{g}.n_entities", "三元组数": f"{g}.n_triples", "关系数": f"{g}.n_relations",
               "问题数": "n_questions" if ds == "medical" else "n_sampled_total"}[what]
        return lit(v, f"data/{ds}/summary.json", key, what, fmt)
    w.table("两个数据集的概况", ["项目", "自建医疗小图谱", "MetaQA"], [
        ["实体数", cell(med["kg"]["n_entities"], "medical", "实体数"), cell(mq["kb"]["n_entities"], "metaqa", "实体数")],
        ["三元组数", cell(med["kg"]["n_triples"], "medical", "三元组数"), cell(mq["kb"]["n_triples"], "metaqa", "三元组数")],
        ["关系数", cell(med["kg"]["n_relations"], "medical", "关系数", "{:d}"), cell(mq["kb"]["n_relations"], "metaqa", "关系数", "{:d}")],
        ["问题数", cell(med["n_questions"], "medical", "问题数", "{:d}"), cell(mq["n_sampled_total"], "metaqa", "问题数")],
        ["train / val / test",
         note(f"{med['by_split']['train']} / {med['by_split']['val']} / {med['by_split']['test']}", "data/medical/summary.json", "by_split", "医疗 train / val / test 题数"),
         note(" / ".join(f"{mq['sample_sizes'][s] * hops:,}" for s in ("train", "val", "test")), "data/metaqa/summary.json", "sample_sizes × per_hop 的跳数", "MetaQA train / val / test 题数")],
        ["跳数", "2–4", "1–3"],
        ["路径约束", "不重复任何实体", "不回到主题实体"],
        ["答案类型", "有", "无"],
    ], col_widths_cm=[3.2, 5.4, 4.8])

    # ---------------- 三 ----------------
    w.h1("三、算法设计与实现")
    SECTION[0] = "三、3.1 算法原理"
    w.h2("3.1 算法原理")
    P(
        "框架分四层（图 1）。搜索层是 BFS、A* 和 MCTS 三套内核；优化层用遗传算法在验证集上调先验权重；"
        "大模型语义引导在展开节点时对候选动作组做判断；对比式检索和小样本校准两个模块不调用大模型，用来抑制大模型的误判。"
        "另有一个演示系统把整条流程封装起来。"
    )
    w.figure(FIGURES_DIR / "fig_framework.png", "混合推理框架示意图")
    P(
        "状态记录当前实体、深度、已走过的实体序列和关系序列，动作是（关系，方向，对端实体），方向区分沿关系正向走和逆向走。"
        "搜索时把同一个实体沿同一个（关系，方向）能到达的实体放成一组，叫候选动作组；大模型按组判断、不逐条边判断，"
        "这样一次请求能覆盖整个分支。目标是深度等于问题跳数、并且实体类型与答案类型相符的节点（MetaQA 没有答案类型，只看深度）。"
        "A* 型最佳优先搜索的优先级是 f(n) = g(n) − V(n)，g 是已走跳数，V 是启发函数给出的价值；BFS 是对照用的盲搜。"
        "MCTS 用 " + num("datasets", "medical", "main_meta", "mcts_iters", fmt="{:d}", what="MCTS 迭代次数")
        + " 次迭代，选择阶段用带先验的 UCT 公式，先验是子节点价值的 softmax；模拟阶段从叶子按价值的 softmax 采样走到指定跳数，"
        "回报是整条路径逐步价值的 sigmoid 均值；答案取被访问最多的目标节点。MCTS 的模拟阶段只查内容缓存、不发请求，"
        "只有展开一个树节点时才调用大模型。"
    )
    g = D["medical"]["ga"]
    P(
        "价值函数 V(n) = θ·f(n)，8 个特征里有 6 个不依赖大模型：上一步关系与问句的词面匹配度、当前实体到答案类型的图距离、"
        "实体名是否出现在问句里、实体的度数（1 / (1 + ln(1 + 度数))，越不是枢纽节点越大）、是否走了反向边、这一步的关系是否在路径里重复出现；"
        "另外两个是大模型分数和检索支持度，都减 0.5 做中心化，没有信息时取 0。手工权重沿用课程报告里的设定。"
        "遗传算法只调 6 个先验权重，染色体是实数向量，每个分量限制在给定区间内；适应度 = 100 × 验证集准确率 − 0.15 × 平均扩展节点数 "
        "− 30 × 未找到比例，用 A* 在验证集上跑出来，不接大模型，所以这一步没有接口费用。种群 "
        + num("datasets", "medical", "ga", "pop_size", fmt="{:d}", what="GA 种群规模") + "、" + num("datasets", "medical", "ga", "generations", fmt="{:d}", what="GA 代数")
        + " 代、随机种子 " + num("datasets", "medical", "ga", "seed", fmt="{:d}", what="GA 随机种子")
        + "，保留 2 个精英，锦标赛选择（k = 3）、均匀交叉、高斯变异，初始种群里有 1 个手工权重的扰动版，其余在区间内随机生成。"
    )
    SECTION[0] = "三、3.2 大模型语义引导"
    w.h2("3.2 大模型语义引导")
    cache_share = note(f"{N['api']['tokens']['cache_hit'] / N['api']['tokens']['prompt'] * 100:.1f}%", "results/audit/all.json",
                       "tokens.cache_hit ÷ tokens.prompt", "服务商缓存命中占输入 token 的比例")
    trial = run_of("trial_01")
    P(
        "每展开一个节点，判断器把这个节点的问题、起点、已走路径和候选动作组交给大模型，每个候选组列出方向、关系和至多 3 个示例实体。"
        "提示词的固定部分（任务说明和关系释义）放在最前面，问题相关的内容放在后面，这样大量请求能命中服务商的上下文缓存："
        "全部实验里，缓存命中占输入 token 的 " + cache_share + "。模型按要求逐行输出编号、合法或不合法、0 到 100 的整数分数；"
        "判为不合法的组不生成子节点。经过检索筛选后剩下的候选组不多于一个时没有选择的余地，不发请求；每题最多 "
        + num("datasets", "medical", "main_meta", "cap_per_question", fmt="{:d}", what="每题请求上限")
        + " 条请求。模型偶尔只回答一部分候选：试跑的 " + lit(trial["sources"]["api"], "results/audit/all.json", "runs[trial_01].sources.api", "试跑的真实调用数")
        + " 次真实调用里有 " + lit(trial["parse"]["requests_with_fail"], "results/audit/all.json", "runs[trial_01].parse.requests_with_fail", "试跑里没有回答全部候选的请求数")
        + " 次。本文的处理是没有回答的组当作没有大模型信息、不剪枝，提示词不做改动，并在结果里报告这一比例。"
        "为了区分模型本身的错误和外部噪声，判断器还带一个按固定种子随机翻转判断的开关，只用于噪声实验。"
    )
    SECTION[0] = "三、3.3 对比式检索与小样本校准"
    w.h2("3.3 对比式检索与小样本校准")
    P(
        "对比式检索的案例库只用训练划分建立，医疗 " + num("datasets", "medical", "casebase", "info", "n_cases", fmt="{:,}", what="医疗案例数")
        + " 条、MetaQA " + num("datasets", "metaqa", "casebase", "info", "n_cases", fmt="{:,}", what="MetaQA 案例数") + " 条。"
        "一条案例对应“某类问题、走到某一步、考虑某个候选组”，由两个向量表示：问句类型向量是问句对每种关系的词面匹配度，"
        "路径结构向量是候选组的关系 one-hot、路径里已经用过的关系、是否逆向和当前深度的 one-hot。"
        "两条案例的相似度是两个余弦相似度的乘积，两个向量都对得上时才接近 1。"
        "支持度 = 0.5 + 0.5 × Σw_i(2y_i − 1) / Σw_i，权重 w_i 是相似度的平方，只取相似度不低于 "
        + num("datasets", "medical", "casebase", "info", "min_sim", fmt="{:.2f}", what="可比案例的最低相似度")
        + " 的前 " + num("datasets", "medical", "casebase", "info", "k", fmt="{:d}", what="每个候选组最多用的案例数")
        + " 条，正例把支持度推向 1、负例推向 0；可比案例不足 " + num("datasets", "medical", "casebase", "info", "min_cases", fmt="{:d}", what="最少案例数")
        + " 条时视为没有证据。检索证据有三个作用：支持度低于 0.2 的组在问大模型之前就筛掉；"
        "大模型放行了证据否定的组，就标记为疑似幻觉并降权；大模型否定了证据支持的组（支持度高于 0.8），就标记并保留。"
    )
    P(
        "小样本校准分两步。先用校准集里正例、负例的大模型平均分把分数拉开：s* = clip((s − μ_neg) / (μ_pos − μ_neg), 0, 1)，"
        "样本少时两个均值向默认值收缩。再拟合融合权重：V = V_prior + w_llm(s* − 0.5) + w_ct(c − 0.5)，两个 w 用逻辑回归学，"
        "罚项系数是 κ 除以标注问题数（κ = 20），标注越少 w 越靠近 0，也就是越偏向符号先验。"
        "训练记录来自校准问题上一次不剪枝的 A* 搜索，每个（已走路径, 候选组）记一条：先验价值取组内各对端实体的平均值，"
        "大模型分数、检索支持度和金标标签本来就是按组给的。主对比用的校准器用 "
        + num("datasets", "medical", "calibration", "calib_n", fmt="{:d}", what="校准问题数") + " 道训练划分里的问题拟合，"
        "医疗 " + num("datasets", "medical", "calibration", "n_records", fmt="{:,}", what="医疗校准记录数") + " 条记录、MetaQA "
        + num("datasets", "metaqa", "calibration", "n_records", fmt="{:,}", what="MetaQA 校准记录数") + " 条。"
    )
    SECTION[0] = "三、3.4 系统实现"
    w.h2("3.4 系统实现")
    P(
        "演示系统由 FastAPI 后端和自己写的网页前端组成（图 2）。页面选一个数据集和问题（也可以直接输入问句，后端用问句里出现的实体名和关系词"
        "认出起点和跳数），选系统后点运行，页面显示答案、推理路径、扩展节点数等统计、搜索树和幻觉标记；点搜索树上的节点，"
        "能看到该节点每个候选组的大模型判断、检索支持度和最终处理。系统默认只用本机已有的内容缓存，不向大模型发任何请求；"
        "“现场调用大模型”开关打开后才真实调用，每次运行有单独的费用上限（0.1 元），页面会显示这一次用了多少次调用、花了多少钱。"
    )
    w.figure(FIGURES_DIR / "demo_interface.png",
             "演示系统界面（Hybrid 系统在医疗小图谱上的一道 2 跳题；检索证据保留了一个被大模型否定的候选组，标为“证据保留”）", width_cm=13.5)

    # ---------------- 四 ----------------
    w.h1("四、测试结果与分析")
    SECTION[0] = "四、4.1 测试环境"
    w.h2("4.1 测试环境")
    trial_cost = sum(r["cost_cny"]["by_time_of_day"] for r in AUDIT if r["run"].startswith("trial"))
    this_round = note(f"{N['api']['cost_by_time_cny'] - trial_cost:.2f}", "results/audit/all.json",
                      "cost_cny.by_time_of_day 按运行名求和，去掉试跑（trial_*）", "这一轮实验的费用（元）")
    P(
        "实验在 2.1 节所述的笔记本电脑上完成，大模型为 DeepSeek 在线 API 的 deepseek-flash，调用日期 2026 年 12 月 20 日，全部在空闲时段。"
        "扩展节点上限每题医疗 " + num("datasets", "medical", "main_meta", "budget", fmt="{:,}", what="医疗每题扩展节点上限") + "、MetaQA "
        + num("datasets", "metaqa", "main_meta", "budget", fmt="{:,}", what="MetaQA 每题扩展节点上限") + "；GA 的适应度、案例库和校准记录采集用 "
        + num("datasets", "medical", "ga", "budget", fmt="{:d}", what="GA 适应度评估的扩展节点上限")
        + "。接大模型的阶段在测试集全部题目上跑，医疗 " + num("datasets", "medical", "main_meta", "n_test", fmt="{:d}", what="医疗测试题数")
        + " 题、MetaQA " + num("datasets", "metaqa", "main_meta", "n_test", fmt="{:d}", what="MetaQA 测试题数")
        + " 题；噪声扰动取翻转概率 p = " + "、".join(PS) + " 四档；不接大模型的 MCTS 重复 "
        + num("datasets", "medical", "baseline_meta", "mcts_seeds", fmt="{:d}", what="不接大模型的 MCTS 种子数") + " 个随机种子，接大模型的 MCTS 跑 "
        + num("datasets", "medical", "main_meta", "llm_mcts_seeds", fmt="{:d}", what="接大模型的 MCTS 种子数") + " 个种子。"
        "全部实验共 " + num("api", "real_calls", fmt="{:,}", what="真实调用总数") + " 次真实调用（含试跑 "
        + lit(trial["sources"]["api"], "results/audit/all.json", "runs[trial_01].sources.api", "试跑的真实调用数") + " 次），花费 "
        + num("api", "cost_by_time_cny", fmt="{:.2f}", what="总费用（元）") + " 元，其中这一轮的全量实验和留出模板实验 " + this_round + " 元。"
    )
    SECTION[0] = "四、4.2 评价指标"
    w.h2("4.2 评价指标")
    P(
        "准确率用 Hits@1：搜索返回的第一个实体在金标答案集合里就算对。搜索效率用平均扩展节点数，另外记录在扩展上限内没找到答案的题数。"
        "接大模型的系统还统计每题请求数、真实调用数（内容缓存答掉的不算），以及大模型判断对照金标的两项错误率："
        "误杀率是被判为不合法的金标组占有大模型判断的组的比例，误放率是被判为合法的非金标组的比例。"
        "系统名里的后缀含义如下：+LLM 表示接入大模型剪枝，+CT 表示加入对比式检索（检索只当筛子），+Cal 表示加入小样本校准，"
        "Hybrid 同时使用检索和校准，-soft 表示大模型只给分数、不剪枝。"
    )
    SECTION[0] = "四、4.3 结果分析（GA）"
    w.h2("4.3 结果分析")
    P(
        "遗传算法的收敛过程见图 3。医疗上手工权重的验证集准确率是 " + ga("medical", "hand_info.accuracy") + "，适应度 "
        + ga("medical", "hand_fitness") + "；GA 在第 " + best_gen("medical") + " 代找到最优个体，适应度 " + ga("medical", "best_fitness")
        + "，验证集准确率 " + ga("medical", "best_info.accuracy") + "。MetaQA 上手工权重的验证集准确率是 " + ga("metaqa", "hand_info.accuracy")
        + "，GA 在第 " + best_gen("metaqa") + " 代达到最优，最优验证集准确率 " + ga("metaqa", "best_info.accuracy")
        + "。学到的权重里词面匹配度在两个数据集上都顶到了区间上限 1.6，医疗上“关系重复”的惩罚顶到了下限 −1.6，MetaQA 上是 "
        + num("datasets", "metaqa", "ga", "theta", "repeat", what="MetaQA 上 GA 学到的关系重复权重")
        + "。GA 的用时医疗 " + num("datasets", "medical", "ga", "wall_s", fmt="{:.1f}", what="GA 用时（秒）") + " 秒、MetaQA "
        + num("datasets", "metaqa", "ga", "wall_s", fmt="{:,.0f}", what="GA 用时（秒）") + " 秒。测试集上 A*-GA 的准确率是 "
        + acc("medical", "baseline", "A*-GA") + " 和 " + acc("metaqa", "baseline", "A*-GA") + "，比手工权重高 "
        + delta(("datasets", "medical", "baseline", "A*-GA", "accuracy"), ("datasets", "medical", "baseline", "A*-hand", "accuracy"), "医疗上 A*-GA 比 A*-手工高的准确率")
        + " 和 " + delta(("datasets", "metaqa", "baseline", "A*-GA", "accuracy"), ("datasets", "metaqa", "baseline", "A*-hand", "accuracy"), "MetaQA 上 A*-GA 比 A*-手工高的准确率")
        + "，平均扩展节点数从 " + exp("medical", "baseline", "A*-hand") + " 降到 " + exp("medical", "baseline", "A*-GA") + "、从 "
        + exp("metaqa", "baseline", "A*-hand") + " 降到 " + exp("metaqa", "baseline", "A*-GA") + "（表 2）。"
    )
    w.figure(FIGURES_DIR / "fig_ga_convergence.png", "两个数据集上 GA 的收敛过程（虚线是手工权重的适应度）")

    SECTION[0] = "四、4.3 结果分析（主对比）"
    P(
        "全部系统的结果汇总在表 2 和图 4 中。不接大模型的五个系统里，BFS 在医疗上扩展 " + exp("medical", "baseline", "BFS") + " 个节点、准确率 "
        + acc("medical", "baseline", "BFS") + "，在 MetaQA 上扩展 " + exp("metaqa", "baseline", "BFS") + " 个节点、准确率 "
        + acc("metaqa", "baseline", "BFS") + "，还有 " + nf("metaqa", "baseline", "BFS") + " 题在扩展上限内没找到答案。A*-GA 把准确率提到 "
        + acc("medical", "baseline", "A*-GA") + " 和 " + acc("metaqa", "baseline", "A*-GA") + "。MCTS 用 GA 权重后是 "
        + acc_sd("medical", "baseline", "MCTS-GA") + " 和 " + acc_sd("metaqa", "baseline", "MCTS-GA")
        + "，比 A*-GA 低，扩展节点数反而是 A*-GA 的 "
        + ratio(("datasets", "medical", "baseline", "MCTS-GA", "avg_expanded"), ("datasets", "medical", "baseline", "A*-GA", "avg_expanded"), "医疗上 MCTS-GA 与 A*-GA 的扩展节点数之比")
        + "和 " + ratio(("datasets", "metaqa", "baseline", "MCTS-GA", "avg_expanded"), ("datasets", "metaqa", "baseline", "A*-GA", "avg_expanded"), "MetaQA 上 MCTS-GA 与 A*-GA 的扩展节点数之比") + "。"
    )
    P(
        "接入大模型后，医疗上 A*-GA+LLM 把准确率从 " + acc("medical", "baseline", "A*-GA") + " 提到 " + acc("medical", "main", "A*-GA+LLM")
        + "，平均扩展节点数从 " + exp("medical", "baseline", "A*-GA") + " 降到 " + exp("medical", "main", "A*-GA+LLM") + "，每题 "
        + req("medical", "A*-GA+LLM") + " 条请求；MetaQA 上从 " + acc("metaqa", "baseline", "A*-GA") + " 提到 " + acc("metaqa", "main", "A*-GA+LLM")
        + "，扩展节点数从 " + exp("metaqa", "baseline", "A*-GA") + " 降到 " + exp("metaqa", "main", "A*-GA+LLM") + "，每题 "
        + req("metaqa", "A*-GA+LLM") + " 条请求。在更大的 MetaQA 图谱上，大模型的判断让搜索少走了一半左右的扩展节点。"
        "大模型判断的错误以误放为主：A*-GA+LLM 在医疗上误杀 " + jd("medical", "A*-GA+LLM", "raw_deny_gold", "A*-GA+LLM 在医疗上的误杀数")
        + " / " + jd("medical", "A*-GA+LLM", "llm_groups_raw", "A*-GA+LLM 在医疗上有大模型判断的组数") + "、误放 "
        + jd("medical", "A*-GA+LLM", "raw_approve_nongold", "A*-GA+LLM 在医疗上的误放数") + " / "
        + jd("medical", "A*-GA+LLM", "llm_groups_raw", "A*-GA+LLM 在医疗上有大模型判断的组数") + "，在 MetaQA 上误杀 "
        + jd("metaqa", "A*-GA+LLM", "raw_deny_gold", "A*-GA+LLM 在 MetaQA 上的误杀数") + " / "
        + jd("metaqa", "A*-GA+LLM", "llm_groups_raw", "A*-GA+LLM 在 MetaQA 上有大模型判断的组数") + "、误放 "
        + jd("metaqa", "A*-GA+LLM", "raw_approve_nongold", "A*-GA+LLM 在 MetaQA 上的误放数") + " / "
        + jd("metaqa", "A*-GA+LLM", "llm_groups_raw", "A*-GA+LLM 在 MetaQA 上有大模型判断的组数")
        + "。不剪枝、只打分的 A*-GA+LLM-soft 比 A*-GA+LLM 展开的节点多（" + exp("medical", "main", "A*-GA+LLM-soft") + " 对 "
        + exp("medical", "main", "A*-GA+LLM") + "、" + exp("metaqa", "main", "A*-GA+LLM-soft") + " 对 " + exp("metaqa", "main", "A*-GA+LLM")
        + "），看到的大模型判断也多（医疗 " + jd("medical", "A*-GA+LLM-soft", "llm_groups_raw", "A*-GA+LLM-soft 在医疗上有大模型判断的组数")
        + " 组、MetaQA " + jd("metaqa", "A*-GA+LLM-soft", "llm_groups_raw", "A*-GA+LLM-soft 在 MetaQA 上有大模型判断的组数")
        + " 组）。它的准确率是 " + acc("medical", "main", "A*-GA+LLM-soft") + " 和 " + acc("metaqa", "main", "A*-GA+LLM-soft")
        + "：在医疗上和不接大模型的 A*-GA 相同，在 MetaQA 上拿到了大部分收益（A*-GA 是 " + acc("metaqa", "baseline", "A*-GA")
        + "），说明大模型分数参与排序本身就起作用，而剪枝的作用主要是把扩展节点数进一步压下来。"
    )
    P(
        "MCTS 接上同一套判断器后是 " + acc("medical", "main", "MCTS-GA+LLM") + " 和 " + acc("metaqa", "main", "MCTS-GA+LLM")
        + "，但每题请求多（MetaQA " + req("metaqa", "MCTS-GA+LLM") + " 条，有 "
        + num("datasets", "metaqa", "main", "MCTS-GA+LLM", "n_questions_capped", fmt="{:d}", what="撞到请求上限的题数")
        + " 题撞到 40 条的上限），扩展节点数是 A*-GA+LLM 的 "
        + ratio(("datasets", "medical", "main", "MCTS-GA+LLM", "avg_expanded"), ("datasets", "medical", "main", "A*-GA+LLM", "avg_expanded"), "医疗上 MCTS-GA+LLM 与 A*-GA+LLM 的扩展节点数之比")
        + "和 " + ratio(("datasets", "metaqa", "main", "MCTS-GA+LLM", "avg_expanded"), ("datasets", "metaqa", "main", "A*-GA+LLM", "avg_expanded"), "MetaQA 上 MCTS-GA+LLM 与 A*-GA+LLM 的扩展节点数之比")
        + "。MCTS-Hybrid 是 " + acc("medical", "main", "MCTS-Hybrid") + " 和 " + acc("metaqa", "main", "MCTS-Hybrid")
        + "，扩展节点数比 Hybrid 多（" + exp("medical", "main", "MCTS-Hybrid") + " 对 " + exp("medical", "main", "Hybrid") + "、"
        + exp("metaqa", "main", "MCTS-Hybrid") + " 对 " + exp("metaqa", "main", "Hybrid") + "）。"
    )
    P(
        "校准的作用在两个数据集上不一样。医疗上 A*-GA+LLM+Cal 和 A*-GA+LLM 准确率相同，都是 " + acc("medical", "main", "A*-GA+LLM+Cal")
        + "；MetaQA 上从 " + acc("metaqa", "main", "A*-GA+LLM") + " 提到 " + acc("metaqa", "main", "A*-GA+LLM+Cal")
        + "。校准器学到的两个融合权重 w_llm、w_ct 都不大（n = 40 时医疗 " + fit("medical", 40, "w_llm") + " 和 " + fit("medical", 40, "w_ct") + "，MetaQA "
        + fit("metaqa", 40, "w_llm") + " 和 " + fit("metaqa", 40, "w_ct") + "），说明大模型分数和检索支持度只是对符号先验做小修。"
    )
    P(
        "检索筛选的效果要分两面看。医疗上 A*-GA+LLM+CT 和 Hybrid 的准确率都是 " + acc("medical", "main", "Hybrid") + "，扩展节点数 "
        + exp("medical", "main", "Hybrid") + "，每题只发 " + req("medical", "Hybrid") + " 条请求；Hybrid 检索筛掉了 "
        + jd("medical", "Hybrid", "filtered_groups", "Hybrid 在医疗上筛掉的候选组数") + " 个候选组，其中金标组 "
        + jd("medical", "Hybrid", "filtered_gold", "Hybrid 在医疗上筛掉的金标组数") + " 个，没有造成失分。MetaQA 上两个系统降到 "
        + acc("metaqa", "main", "A*-GA+LLM+CT") + " 和 " + acc("metaqa", "main", "Hybrid") + "，有 " + nf("metaqa", "main", "Hybrid")
        + " 题找不到答案：检索在问大模型之前筛掉了 " + jd("metaqa", "Hybrid", "filtered_groups", "Hybrid 在 MetaQA 上筛掉的候选组数")
        + " 个组，其中金标组 " + jd("metaqa", "Hybrid", "filtered_gold", "Hybrid 在 MetaQA 上筛掉的金标组数")
        + " 个，这些组大模型根本没有机会看到。分跳数看，1 跳和 2 跳上两个检索系统和只用大模型的系统只差一题（1 跳 "
        + hop("metaqa", "A*-GA+LLM", "1") + " 对 " + hop("metaqa", "A*-GA+LLM+CT", "1") + "，2 跳 " + hop("metaqa", "A*-GA+LLM", "2")
        + " 对 " + hop("metaqa", "A*-GA+LLM+CT", "2") + "），差距全在 3 跳：A*-GA+LLM 是 "
        + hop("metaqa", "A*-GA+LLM", "3") + "，A*-GA+LLM+CT 是 " + hop("metaqa", "A*-GA+LLM+CT", "3") + "，Hybrid 是 "
        + hop("metaqa", "Hybrid", "3") + "。交叉核对标记了 " + jd("metaqa", "A*-GA+LLM+CT", "flags", "A*-GA+LLM+CT 在 MetaQA 上标记的疑似幻觉数")
        + " 个被大模型否定、但检索证据支持的组并把它们保留下来，其中 " + jd("metaqa", "A*-GA+LLM+CT", "rescued_true", "其中确实是金标的组数")
        + " 个确实是金标。代价的另一面是调用量：每题请求从 " + req("metaqa", "A*-GA+LLM") + " 条降到 " + req("metaqa", "A*-GA+LLM+CT")
        + " 条，真实调用从 " + calls("metaqa", "A*-GA+LLM") + " 次降到 " + calls("metaqa", "A*-GA+LLM+CT") + " 次。"
    )
    SECTION[0] = "表2"
    label = {"BFS": "BFS", "A*-hand": "A*-手工", "A*-GA": "A*-GA", "MCTS-hand": "MCTS-手工", "MCTS-GA": "MCTS-GA"}
    rows = []
    for stage, names in (("baseline", ["BFS", "A*-hand", "A*-GA", "MCTS-hand", "MCTS-GA"]),
                         ("main", ["A*-GA+LLM", "A*-GA+LLM-soft", "A*-GA+LLM+Cal", "A*-GA+LLM+CT", "Hybrid", "MCTS-GA+LLM", "MCTS-Hybrid"])):
        for n in names:
            f = acc_sd if stage == "baseline" and n.startswith("MCTS") else acc
            rows.append([label.get(n, n), f("medical", stage, n), exp("medical", stage, n), nf("medical", stage, n),
                         f("metaqa", stage, n), exp("metaqa", stage, n), nf("metaqa", stage, n)])
    w.table("主对比结果（测试集；MCTS 报均值 ± 标准差）",
            ["系统", "医疗\n准确率", "医疗\n扩展", "医疗\n未找到", "MetaQA\n准确率", "MetaQA\n扩展", "MetaQA\n未找到"], rows,
            col_widths_cm=[3.3, 2.3, 1.6, 1.8, 2.3, 1.6, 2.0], font_pt=9.0)
    w.figure(FIGURES_DIR / "fig_main_comparison.png", "主对比：上排是准确率，下排是平均扩展节点数（对数坐标）")

    SECTION[0] = "四、4.3 结果分析（噪声扰动）"
    P(
        "把大模型判断按概率 p 随机翻转，准确率的变化见表 3 和图 5。只用大模型剪枝的 A*-GA+LLM 对噪声很敏感：医疗上从 "
        + acc("medical", "main", "A*-GA+LLM") + " 降到 " + "、".join(acc("medical", "noise", "A*-GA+LLM", p) for p in PS) + "，MetaQA 上从 "
        + acc("metaqa", "main", "A*-GA+LLM") + " 降到 " + "、".join(acc("metaqa", "noise", "A*-GA+LLM", p) for p in PS)
        + "。带检索筛选的两个系统下降得慢得多，p = 0.5 时医疗为 " + acc("medical", "noise", "A*-GA+LLM+CT", "0.5") + " 和 "
        + acc("medical", "noise", "Hybrid", "0.5") + "，MetaQA 为 " + acc("metaqa", "noise", "A*-GA+LLM+CT", "0.5") + " 和 "
        + acc("metaqa", "noise", "Hybrid", "0.5") + "；在 MetaQA 上从 p = 0.1 起它们就高于只用大模型的系统。"
        "原因在于检索筛选在问大模型之前就把大部分组筛掉了，剩下要问大模型的组很少，被翻转的判断也就少（MetaQA 上 p = 0.5 时 A*-GA+LLM 被翻转 "
        + flips("metaqa", "0.5", "A*-GA+LLM") + " 次，A*-GA+LLM+CT 只有 " + flips("metaqa", "0.5", "A*-GA+LLM+CT")
        + " 次），并且翻转后的判断和检索证据冲突的地方会被交叉核对标记出来。Hybrid 和 A*-GA+LLM+CT 的曲线几乎重合，医疗上 p = 0.3 和 0.5 时 "
        "Hybrid 都高 " + delta(("datasets", "medical", "noise", "0.3", "Hybrid", "accuracy"), ("datasets", "medical", "noise", "0.3", "A*-GA+LLM+CT", "accuracy"), "p=0.3 时 Hybrid 比 A*-GA+LLM+CT 高的准确率")
        + "（p = 0.3 时 " + acc("medical", "noise", "Hybrid", "0.3") + " 对 " + acc("medical", "noise", "A*-GA+LLM+CT", "0.3") + "，p = 0.5 时 "
        + acc("medical", "noise", "Hybrid", "0.5") + " 对 " + acc("medical", "noise", "A*-GA+LLM+CT", "0.5") + "）。"
    )
    SECTION[0] = "表3"
    rows = []
    for ds, name in (("medical", "医疗"), ("metaqa", "MetaQA")):
        for n in ("A*-GA+LLM", "A*-GA+LLM+CT", "Hybrid"):
            rows.append([f"{name} {n}", acc(ds, "main", n)] + [acc(ds, "noise", n, p) for p in PS])
    w.table("噪声扰动下的准确率（p 是大模型判断被随机翻转的概率；p = 0 即主对比）",
            ["数据集 / 系统", "p = 0", "p = 0.1", "p = 0.2", "p = 0.3", "p = 0.5"], rows, col_widths_cm=[4.4, 1.9, 1.9, 1.9, 1.9, 1.9], font_pt=9.5)
    w.figure(FIGURES_DIR / "fig_noise_robustness.png", "噪声扰动下的准确率")

    SECTION[0] = "四、4.3 结果分析（标注样本量曲线）"
    sizes = sorted(int(k) for k in D["medical"]["curve"])
    P(
        "校准器只用 " + "、".join(str(s) for s in sizes) + " 道题的记录拟合时，Hybrid 的准确率在医疗上都是 "
        + acc("medical", "curve", "5") + "，在 MetaQA 上都是 " + acc("metaqa", "curve", "5") + "，扩展节点数也不变（医疗 "
        + exp("medical", "curve", "5") + "、MetaQA " + exp("metaqa", "curve", "5") + "，图 6）。曲线是平的：医疗上准确率已经饱和；"
        "MetaQA 上搜索路径主要由检索筛选决定，w_llm 从 " + fit("metaqa", 5, "w_llm") + " 变到 " + fit("metaqa", 20, "w_llm")
        + " 并没有改变哪些组被展开。这条曲线说明在本文的设置下很少的标注就够用，但也说明校准在这个框架里起的作用有限。"
    )
    w.figure(FIGURES_DIR / "fig_calibration_curve.png", "标注样本量曲线（Hybrid 的准确率）")

    SECTION[0] = "四、4.3 结果分析（留出模板实验）"
    P(
        "两个数据集的问题都由模板生成，同一模板在训练和测试里都会出现，所以对比检索找到的“可比案例”实际上接近按模板查金标关系链。"
        "为了看检索证据对没见过的模板还有没有效，本文让检索打分时排除与当前问题同模板的案例（图 7）。只用检索筛、不接大模型的 A*-GA+CT，"
        "医疗上从 " + acc("medical", "heldout", "A*-GA+CT", "normal") + " 降到 " + acc("medical", "heldout", "A*-GA+CT", "heldout")
        + "，MetaQA 上从 " + acc("metaqa", "heldout", "A*-GA+CT", "normal") + " 降到 " + acc("metaqa", "heldout", "A*-GA+CT", "heldout")
        + "，低于完全不接检索的 A*-GA（" + acc("metaqa", "baseline", "A*-GA") + "）。接大模型的两个系统在医疗上降到 "
        + acc("medical", "heldout", "A*-GA+LLM+CT", "heldout") + "，在 MetaQA 上都降到 " + acc("metaqa", "heldout", "A*-GA+LLM+CT", "heldout")
        + "，有 " + num("datasets", "metaqa", "heldout", "A*-GA+LLM+CT", "heldout", "not_found", fmt="{:d}", what="留出模板后找不到答案的题数")
        + " 题找不到答案，因为别的模板留下的“可比案例”把 "
        + num("datasets", "metaqa", "heldout", "A*-GA+LLM+CT", "heldout", "judge", "filtered_gold", fmt="{:d}", what="留出模板后被筛掉的金标组数")
        + " 个金标组筛掉了。检索证据的作用几乎全部来自同模板的案例，对没见过的模板没有帮助，甚至是负作用。"
    )
    w.figure(FIGURES_DIR / "fig_heldout_template.png", "留出模板实验：同一系统用全部案例和排除同模板案例时的准确率（虚线是不接检索的对照系统）")

    SECTION[0] = "四、4.3 结果分析（接口用量）"
    def st(ds, stage, key, what, fmt="{:,}"):
        return lit(stage_llm(ds, stage)[key], f"results/full/{ds}/{STAGE_FILE[stage]}", f"llm.{key}", what, fmt)
    P(
        "各阶段的接口用量见表 4。医疗主对比真实调用 " + st("medical", "主对比", "api_calls", "医疗主对比的真实调用数") + " 次，噪声阶段 "
        + st("medical", "噪声", "api_calls", "医疗噪声阶段的真实调用数") + " 次，校准记录 " + st("medical", "校准记录", "api_calls", "医疗校准记录的真实调用数")
        + " 次，留出模板 " + st("medical", "留出模板", "api_calls", "医疗留出模板阶段的真实调用数")
        + " 次，几个阶段合计 " + lit(sum(stage_llm("medical", s)["cost_by_time_cny"] for s in STAGE_FILE), "results/full/medical/*.json",
                                        "各阶段 llm.cost_by_time_cny 之和", "医疗几个阶段的费用合计（元）", "{:.2f}")
        + " 元；MetaQA 主对比 " + st("metaqa", "主对比", "api_calls", "MetaQA 主对比的真实调用数") + " 次、噪声 "
        + st("metaqa", "噪声", "api_calls", "MetaQA 噪声阶段的真实调用数") + " 次、校准 " + st("metaqa", "校准记录", "api_calls", "MetaQA 校准记录的真实调用数")
        + " 次、留出模板 " + st("metaqa", "留出模板", "api_calls", "MetaQA 留出模板阶段的真实调用数") + " 次，合计 "
        + lit(sum(stage_llm("metaqa", s)["cost_by_time_cny"] for s in STAGE_FILE), "results/full/metaqa/*.json",
              "各阶段 llm.cost_by_time_cny 之和", "MetaQA 几个阶段的费用合计（元）", "{:.2f}")
        + " 元，其中 MCTS-GA+LLM 一个系统就占了 " + calls("metaqa", "MCTS-GA+LLM") + " 次。解析失败的比例很低：校准、主对比、噪声、曲线四个阶段的运行里，医疗有 "
        + lit(run_of("full_medical")["parse"]["groups"] - run_of("full_medical")["parse"]["parsed"], "results/audit/all.json",
              "runs[full_medical_…].parse.groups − parsed", "医疗全量实验里没有解析出判断的候选组数")
        + " 个候选组（" + lit(run_of("full_medical")["parse"]["requests_with_fail"], "results/audit/all.json", "runs[full_medical_…].parse.requests_with_fail", "医疗全量实验里解析失败的请求数")
        + " 次请求），MetaQA 有 "
        + lit(run_of("full_metaqa_1220-2313")["parse"]["groups"] - run_of("full_metaqa_1220-2313")["parse"]["parsed"], "results/audit/all.json",
              "runs[full_metaqa_1220-2313].parse.groups − parsed", "MetaQA 全量实验里没有解析出判断的候选组数")
        + " 个候选组（" + lit(run_of("full_metaqa_1220-2313")["parse"]["requests_with_fail"], "results/audit/all.json", "runs[full_metaqa_1220-2313].parse.requests_with_fail", "MetaQA 全量实验里解析失败的请求数")
        + " 次请求），留出模板阶段没有出现，这些组都按没有大模型信息处理。"
    )
    SECTION[0] = "表4"
    rows = []
    for ds, name in (("medical", "医疗"), ("metaqa", "MetaQA")):
        tot = {"api_calls": 0, "cache_hits": 0, "prompt": 0, "completion": 0, "cost": 0.0}
        for stage in STAGE_FILE:
            l = stage_llm(ds, stage)
            t = l["tokens"]
            cells = [lit(l["api_calls"], f"results/full/{ds}/{STAGE_FILE[stage]}", "llm.api_calls", f"{name}·{stage} 真实调用"),
                     lit(l["cache_hits"], f"results/full/{ds}/{STAGE_FILE[stage]}", "llm.cache_hits", f"{name}·{stage} 缓存答掉"),
                     lit(t["prompt"], f"results/full/{ds}/{STAGE_FILE[stage]}", "llm.tokens.prompt", f"{name}·{stage} 输入 token", "{:,}"),
                     lit(t["completion"], f"results/full/{ds}/{STAGE_FILE[stage]}", "llm.tokens.completion", f"{name}·{stage} 输出 token", "{:,}"),
                     lit(l["cost_by_time_cny"], f"results/full/{ds}/{STAGE_FILE[stage]}", "llm.cost_by_time_cny", f"{name}·{stage} 费用", "{:.4f}")]
            for k, v in zip(tot, (l["api_calls"], l["cache_hits"], t["prompt"], t["completion"], l["cost_by_time_cny"])):
                tot[k] += v
            rows.append([name, stage] + cells)
        rows.append([name, "合计",
                     note(f"{tot['api_calls']:,}", f"results/full/{ds}/{{calibration,main,noise,curve,heldout}}.json", "llm.api_calls 五个阶段之和", f"{name} 真实调用合计"),
                     note(f"{tot['cache_hits']:,}", f"results/full/{ds}/{{calibration,main,noise,curve,heldout}}.json", "llm.cache_hits 五个阶段之和", f"{name} 缓存答掉合计"),
                     note(f"{tot['prompt']:,}", f"results/full/{ds}/{{calibration,main,noise,curve,heldout}}.json", "llm.tokens.prompt 五个阶段之和", f"{name} 输入 token 合计"),
                     note(f"{tot['completion']:,}", f"results/full/{ds}/{{calibration,main,noise,curve,heldout}}.json", "llm.tokens.completion 五个阶段之和", f"{name} 输出 token 合计"),
                     note(f"{tot['cost']:.4f}", f"results/full/{ds}/{{calibration,main,noise,curve,heldout}}.json", "llm.cost_by_time_cny 五个阶段之和", f"{name} 费用合计")])
    w.table("各阶段的接口用量（真实调用不含内容缓存答掉的请求）",
            ["数据集", "阶段", "真实调用", "缓存答掉", "输入 token", "输出 token", "费用 / 元"], rows,
            col_widths_cm=[1.7, 2.1, 2.0, 2.0, 2.6, 2.4, 2.1], font_pt=9.5)
    P(
        "把两个数据集放在一起看，大模型语义引导的价值主要体现在 MetaQA：A*-GA+LLM 把准确率从 " + acc("metaqa", "baseline", "A*-GA") + " 提到 "
        + acc("metaqa", "main", "A*-GA+LLM") + "，加校准后到 " + acc("metaqa", "main", "A*-GA+LLM+Cal") + "，同时把扩展节点数从 "
        + exp("metaqa", "baseline", "A*-GA") + " 降到 " + exp("metaqa", "main", "A*-GA+LLM") + "（加校准 " + exp("metaqa", "main", "A*-GA+LLM+Cal") + "）。"
        "检索筛选有得有失：它把调用量压到原来的几分之一，在噪声下稳得多，"
        "代价是在 MetaQA 的 3 跳题上把金标组筛掉。留出模板实验查清楚了它的证据来源，这也是 5.2 节改进方向的依据。"
    )

    # ---------------- 五 ----------------
    w.h1("五、问题与改进思路")
    SECTION[0] = "五、5.1 实践中遇到的核心问题及解决办法"
    w.h2("5.1 实践中遇到的核心问题及解决办法")
    mm = "mcts_memo_diagnostic", "datasets"
    P(
        "MCTS 和大模型判断器的配合上出过两个问题。试跑时发现 MCTS 的模拟阶段用不上大模型判断，查下去是客户端“只查缓存”的接口返回的是整段 JSON 原文"
        "而不是模型正文，解析出来永远是空。修掉之后又发现一个更隐蔽的问题：模拟阶段走过的状态会在判断器里留下一条“没有大模型信息”的记录，"
        "等这个状态后来被真正展开时，判断器直接沿用了这条记录，不再向大模型发请求。修复之后用干跑统计（scripts/diag_mcts_memo.py），"
        "这类展开时需要重新判断的节点在医疗上占全部展开节点的 " + pct(*mm, "medical", "MCTS-GA+LLM", "ratio", what="MCTS-GA+LLM 在医疗上受影响的节点占比")
        + "（MCTS-GA+LLM）和 " + pct(*mm, "medical", "MCTS-Hybrid", "ratio", what="MCTS-Hybrid 在医疗上受影响的节点占比")
        + "（MCTS-Hybrid），在 MetaQA 上占 " + pct(*mm, "metaqa", "MCTS-GA+LLM", "ratio", what="MCTS-GA+LLM 在 MetaQA 上受影响的节点占比")
        + " 和 " + pct(*mm, "metaqa", "MCTS-Hybrid", "ratio", what="MCTS-Hybrid 在 MetaQA 上受影响的节点占比")
        + "，都在第 2 层及更深。改成“模拟阶段留下的记录，展开时重新判断一次”之后，这两个系统才真正做到每展开一个节点问一次。"
    )
    P(
        "校准记录的粒度也不对。最初的实现按候选边记录，一个候选组有多少个对端实体就记多少条，大模型分数和金标标签却是按组给的，"
        "结果 MetaQA 上成员多的大组被重复计权：按候选边记录时，40 道校准问题的干跑就记出了 " + old_records()
        + " 条记录。改成每个（已走路径, 候选组）记一条、先验价值取组内平均值之后，实际采集到 "
        + num("datasets", "metaqa", "calibration", "n_records", fmt="{:,}", what="MetaQA 校准记录数") + " 条。"
    )
    P(
        "对比式检索的筛除阈值只检查过起点处。在测试集起点处，医疗有 "
        + pct("retrieval_root_gold", "medical", "frac_support_gt_0.8", what="医疗起点处支持度高于 0.8 的金标组占比")
        + " 的金标组支持度高于 0.8，没有一个低于 0.2；MetaQA 的起点处是 "
        + pct("retrieval_root_gold", "metaqa", "frac_support_gt_0.8", what="MetaQA 起点处支持度高于 0.8 的金标组占比")
        + "，低于 0.2 的只有 " + pct("retrieval_root_gold", "metaqa", "frac_support_lt_0.2", what="MetaQA 起点处支持度低于 0.2 的金标组占比")
        + "。但这个检查只覆盖起点，4.3 节看到在 MetaQA 更深的层上它仍然筛掉了 "
        + jd("metaqa", "Hybrid", "filtered_gold", "Hybrid 在 MetaQA 上筛掉的金标组数") + " 个金标组。"
    )
    P(
        "费用和时段是工程上要处理的事。批量实验如果落在工作日白天，价格是空闲时段的两倍。实验脚本默认不在高峰时段发请求，"
        "预算护栏按每个请求的最坏情况做预留；正式跑之前先用干跑统计了校准、主对比、噪声、曲线四个阶段的请求数上界（医疗 "
        + lit(dryrun_bound("medical"), "results/full/dryrun_medical.log", "各阶段“干跑请求”之和加校准记录的 dry_run_prompts", "医疗干跑请求数上界", "{:,}")
        + " 条、MetaQA " + lit(dryrun_bound("metaqa"), "results/full/dryrun_metaqa.log", "各阶段“干跑请求”之和加校准记录的 dry_run_prompts", "MetaQA 干跑请求数上界", "{:,}")
        + " 条）。实际两个数据集的真实调用合计 "
        + lit(N["api"]["real_calls"] - trial["sources"]["api"], "results/audit/all.json", "runs 里真实调用总数减去试跑 trial_01", "这一轮的真实调用数")
        + " 次，远低于上界，原因是同一问题在不同系统、不同噪声档位下的搜索路径大量重叠，这些请求都由内容缓存答掉了。"
    )
    w.h2("5.2 后续实验与优化方向建议")
    SECTION[0] = "五、5.2 后续实验与优化方向建议"
    P(
        "检索筛选的改进是最直接的方向。既然它的证据主要来自同模板的案例，就不应该当作硬筛子用。可以按可比案例的数量和相似度分布给支持度"
        "一个置信度，只在案例足够多、意见足够一致时才筛掉候选组；或者把支持度作为一个代价项放进价值函数，而不是直接剪枝。"
    )
    P(
        "模板之外，还需要一个不是由模板生成的问题集来检验框架，否则对比式检索的作用很难和“记住模板”区分开。"
        "大模型方面，本文只试了一个模型、一种提示词，误放率在医疗上是 "
        + num("datasets", "medical", "main", "A*-GA+LLM", "judge", "raw_approve_nongold_rate", fmt="{:.1%}", what="A*-GA+LLM 在医疗上的误放率")
        + "，换提示词或换模型后判断质量怎么变，还没有数据。"
        "MCTS 和判断器的配合也值得再看：它的请求集中在 40 条上限附近，说明树搜索展开节点的顺序和大模型按需调用的方式并不完全匹配。"
    )

    # ---------------- 六 ----------------
    w.h1("六、结论")
    SECTION[0] = "六、6.1 算法实践全程回顾"
    w.h2("6.1 算法实践全程回顾")
    P(
        "本次实践从课堂报告里的模拟器出发，做了一个把符号搜索和大模型判断结合起来的多跳问答框架，并在真实大模型上做了完整的实验。"
        "框架用 A* 型最佳优先搜索和 MCTS 作内核，用遗传算法在验证集上调先验权重，大模型只在展开节点时判断候选动作组的合法性，"
        "对比式检索和小样本校准用来抑制误判。在自建医疗小图谱和 MetaQA 的测试集上，遗传算法把不接大模型的 A* 准确率从 "
        + acc("medical", "baseline", "A*-hand") + " 提到 " + acc("medical", "baseline", "A*-GA") + "、从 " + acc("metaqa", "baseline", "A*-hand")
        + " 提到 " + acc("metaqa", "baseline", "A*-GA") + "；接入大模型后 A*-GA+LLM 达到 " + acc("medical", "main", "A*-GA+LLM") + " 和 "
        + acc("metaqa", "main", "A*-GA+LLM") + "，加校准后 MetaQA 上是 " + acc("metaqa", "main", "A*-GA+LLM+Cal")
        + "；检索筛选在医疗上保持 " + acc("medical", "main", "Hybrid") + "，在 MetaQA 上降到 " + acc("metaqa", "main", "A*-GA+LLM+CT")
        + "。噪声实验里带检索筛选的 Hybrid 在 p = 0.5 时仍有 " + acc("medical", "noise", "Hybrid", "0.5") + " 和 "
        + acc("metaqa", "noise", "Hybrid", "0.5") + "。全部实验 " + num("api", "real_calls", fmt="{:,}", what="真实调用总数") + " 次真实调用，花费 "
        + num("api", "cost_by_time_cny", fmt="{:.2f}", what="总费用（元）") + " 元。"
    )
    w.h2("6.2 提炼收获")
    SECTION[0] = "六、6.2 提炼收获"
    P(
        "这次实践里体会最深的一点是，实验结果的解释比结果本身更要紧。留出模板实验之前，对比式检索在噪声实验里的表现看起来是它抑制了大模型误判；"
        "排除同模板案例之后准确率明显下降，才知道它的证据几乎全部来自同模板的案例。如果没有这一组实验，论文会把它写成一个通用的稳健性模块。"
        "另一点是工程细节会直接影响结论：MCTS 判断器的缓存问题如果没有发现，这两个系统就有一部分展开节点其实没有问过大模型，"
        "而从结果文件上看不出来。所以正式跑实验之前先用干跑把请求数和记录数核对一遍，比事后排查省事得多。"
    )
    w.h2("6.3 存在的不足与局限性")
    SECTION[0] = "六、6.3 存在的不足与局限性"
    P(
        "本文的不足有四处。两个数据集的问题都由模板生成，训练集和测试集共用模板，对比式检索的表现因此偏乐观，对自然语言问题集还没有验证。"
        "实验只用了 DeepSeek 的一个模型，大模型判断的质量和具体模型、提示词的关系没有做对照。MCTS 接大模型的请求集中在每题 40 条的上限附近，"
        "扩展节点数比 A* 多，这部分实现还有改进空间。自建医疗小图谱只有 "
        + num("data", "medical", "kg", "n_entities", fmt="{:d}", what="实体数") + " 个实体、" + num("data", "medical", "by_split", "test", fmt="{:d}", what="医疗 test 题数")
        + " 道测试题，准确率到达 1.000 之后已经分不出系统之间的差别，这个数据集上的结论只能说明框架能跑通，主要证据来自 MetaQA。"
    )

    # ---------------- 参考文献 ----------------
    w.h1("参 考 文 献")
    for ref in (
        "[1] Hart P E, Nilsson N J, Raphael B. A formal basis for the heuristic determination of minimum cost paths[J]. "
        "IEEE Transactions on Systems Science and Cybernetics, 1968, 4(2): 100-107.",
        "[2] Browne C B, Powley E, Whitehouse D, et al. A survey of monte carlo tree search methods[J]. "
        "IEEE Transactions on Computational Intelligence and AI in Games, 2012, 4(1): 1-43.",
        "[3] Luo L, Li Y F, Haffari G, et al. Reasoning on graphs: Faithful and interpretable large language model reasoning[C]//"
        "The Twelfth International Conference on Learning Representations (ICLR). 2024.",
        "[4] Sun J, Xu C, Tang L, et al. Think-on-Graph: Deep and responsible reasoning of large language model on knowledge graph[C]//"
        "The Twelfth International Conference on Learning Representations (ICLR). 2024.",
        "[5] Lewis P, Perez E, Piktus A, et al. Retrieval-augmented generation for knowledge-intensive NLP tasks[C]//"
        "Advances in Neural Information Processing Systems 33 (NeurIPS 2020). 2020: 9459-9474.",
        "[6] Ji S, Pan S, Cambria E, et al. A survey on knowledge graphs: Representation, acquisition, and applications[J]. "
        "IEEE Transactions on Neural Networks and Learning Systems, 2022, 33(2): 494-514.",
        "[7] DeepSeek. DeepSeek API 文档[EB/OL]. https://api-docs.deepseek.com/zh-cn/quick_start/pricing.",
        "[8] Goldberg D E. Genetic Algorithms in Search, Optimization, and Machine Learning[M]. Reading, MA: Addison-Wesley, 1989.",
        "[9] Zhang Y, Dai H, Kozareva Z, et al. Variational reasoning for question answering with knowledge graph[C]//"
        "Proceedings of the AAAI Conference on Artificial Intelligence. 2018, 32(1).",
    ):
        w.ref(ref)
    w.plain("项目源代码：［GitHub 网址］", before=6)
    notes.append(f"图 {w.n_fig} 张，表 {w.n_tab} 张。")
    return w, notes


def write_map() -> Path:
    out = RESULTS_DIR / "paper_number_map.md"
    lines = [
        "# 论文数字—结果文件对照表",
        "",
        "由 `scripts/build_paper.py` 在生成论文时自动写出，不要手工改。每一行是论文正文或表格里的一个数字。",
        "`results/paper_numbers.json` 由 `scripts/paper_numbers.py` 从各阶段的结果文件汇总；字段一栏里注明“从逐题记录加总”的，",
        "是 `scripts/paper_numbers.py` 从 `results/full/<数据集>/rows/` 下的逐题记录加总得到的。",
        "",
        "| # | 章节 | 数字是什么 | 论文里的写法 | 来源文件 | 字段 |",
        "|---:|---|---|---|---|---|",
    ]
    for i, (sec, what, text, f, jp) in enumerate(USAGE, 1):
        lines.append(f"| {i} | {sec} | {what} | {text} | `{f}` | `{jp}` |")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main() -> None:
    w, notes = build()
    assert w.n_fig == 7 and w.n_tab == 4, notes
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    docx = OUT_DIR / "课程论文.docx"
    w.doc.save(str(docx))
    (OUT_DIR / "正文.txt").write_text("\n\n".join(BODY) + "\n", encoding="utf-8")
    n_cjk = sum(len(re.findall(r"[\u4e00-\u9fff]", t)) for t in BODY)
    n_word = sum(len(re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9@\[\]%.+\-*/=]+", t)) for t in BODY)
    print("已写入", docx)
    print("已写入", write_map(), f"（{len(USAGE)} 行）")
    print(f"正文段落 {len(BODY)} 段；汉字 {n_cjk} 个；按“汉字 + 西文单词”计 {n_word}")
    for n in notes:
        print(n)


if __name__ == "__main__":
    main()
