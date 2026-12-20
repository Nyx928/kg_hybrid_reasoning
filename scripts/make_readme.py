"""生成 README.md：文字部分写在这里，结果表格从 results/paper_numbers.json 里取（不手抄数字）。
用法：python -I scripts/make_readme.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK
    _s.reconfigure(encoding="utf-8")

import json

from kgreason.config import PROJECT_ROOT, RESULTS_DIR

N = json.loads((RESULTS_DIR / "paper_numbers.json").read_text(encoding="utf-8"))
D = N["datasets"]
API = N["api"]
LABEL = {"BFS": "BFS", "A*-hand": "A*-手工", "A*-GA": "A*-GA", "MCTS-hand": "MCTS-手工", "MCTS-GA": "MCTS-GA",
         "A*-GA+LLM": "A*-GA+LLM", "A*-GA+LLM+CT": "A*-GA+LLM+CT", "A*-GA+LLM+Cal": "A*-GA+LLM+Cal", "Hybrid": "Hybrid",
         "MCTS-GA+LLM": "MCTS-GA+LLM", "MCTS-Hybrid": "MCTS-Hybrid", "A*-GA+LLM-soft": "A*-GA+LLM-soft（不剪枝）"}


def acc(s: dict) -> str:
    return f"{s['accuracy']:.3f}" + (f" ± {s['acc_std']:.3f}" if s.get("acc_std") is not None else "")


def calls(s: dict) -> str:
    u = s.get("llm_usage") or {}
    return f"{u.get('api_calls', 0)} / {u.get('cache_hits', 0)}" if u else "—"


def table(ds: str) -> str:
    lines = ["| 系统 | 准确率 | 平均扩展节点数 | 未找到 | 真实调用 / 缓存答掉 |", "|---|---|---|---|---|"]
    for name, s in D[ds]["baseline"].items():
        lines.append(f"| {LABEL[name]} | {acc(s)} | {s['avg_expanded']:.1f} | {s['not_found']} | — |")
    for name, s in D[ds]["main"].items():
        lines.append(f"| {LABEL[name]} | {acc(s)} | {s['avg_expanded']:.1f} | {s['not_found']} | {calls(s)} |")
    return "\n".join(lines)


def noise_table(ds: str) -> str:
    nz = D[ds].get("noise") or {}
    if not nz:
        return "（噪声实验没有结果）"
    ps = sorted(nz, key=float)
    names = list(nz[ps[0]])
    lines = ["| 系统 | " + " | ".join(f"p={p}" for p in ps) + " |", "|---|" + "---|" * len(ps)]
    for name in names:
        lines.append(f"| {LABEL.get(name, name)} | " + " | ".join(f"{nz[p][name]['accuracy']:.3f}" for p in ps) + " |")
    return "\n".join(lines)


def curve_table(ds: str) -> str:
    c = D[ds].get("curve") or {}
    if not c:
        return "（标注样本量曲线没有结果）"
    ns = sorted(c, key=int)
    return "| n | " + " | ".join(ns) + " |\n|---|" + "---|" * len(ns) + "\n| Hybrid 准确率 | " + " | ".join(f"{c[n]['accuracy']:.3f}" for n in ns) + " |"


def heldout_table(ds: str) -> str:
    h = D[ds].get("heldout") or {}
    if not h:
        return "（留出模板实验没有结果）"
    lines = ["| 系统 | 用全部案例（准确率 / 扩展） | 排除同模板案例（准确率 / 扩展） |", "|---|---|---|"]
    for name, v in h.items():
        lines.append(f"| {LABEL.get(name, name)} | {v['normal']['accuracy']:.3f} / {v['normal']['avg_expanded']:.1f} | "
                     f"{v['heldout']['accuracy']:.3f} / {v['heldout']['avg_expanded']:.1f} |")
    return "\n".join(lines)


def cost() -> str:
    t = API["tokens"]
    return (f"{API['real_calls']} 次真实调用，输入 {t.get('prompt', 0):,} tokens（其中服务商缓存命中 {t.get('cache_hit', 0):,}），"
            f"输出 {t.get('completion', 0):,} tokens，按时段价共 {API['cost_by_time_cny']:.4f} 元"
            f"（全按高峰价折算是 {API['cost_all_peak_cny']:.4f} 元）")


README = f"""# 面向知识图谱多跳推理的混合推理框架

《人工智能》期末课程论文（2026 秋）的项目代码。框架把三类东西接在一起做知识图谱上的多跳问答：
经典启发式搜索（A* 型最佳优先、MCTS）、用遗传算法优化的启发函数、以及只做"合法性判断"的大模型语义引导；
再加对比式检索和小样本特征校准两个模块来抑制大模型的误判。全部实验都在本机真实运行，论文里的数字都能在 `results/` 下找到出处。

## 目录

```
kgreason/            核心代码（每个文件开头有说明）
  graph.py           知识图谱的统一表示、邻接索引
  search.py          BFS / A* / MCTS 三套搜索内核，搜索树记录
  features.py        启发函数的 8 个特征、手工权重、GA 的搜索区间
  ga.py              遗传算法
  llm/client.py      DeepSeek 在线 API 客户端（内容缓存、存档、预算护栏、重试）
  llm_judge.py       大模型判断器：按候选动作组判合法、打分，噪声扰动开关
  contrastive.py     对比式检索（案例库只用训练划分；可排除同模板案例）
  calibration.py     小样本特征校准
  datasets.py        数据集加载、划分、规范随机顺序
  metaqa.py          MetaQA 的读取、金标关系链、分层抽样
  data_medical.py    自建医疗小图谱的数据
  questions_medical.py  医疗问题的模板与划分
  evaluate.py        评测：Hits@1、扩展节点数、大模型判断对照金标
scripts/             实验和工具脚本（见下）
app/                 演示系统：FastAPI 后端 + 自己写的网页前端
results/             结果文件、逐题记录、API 请求响应存档
figures/             论文图表（由 scripts/make_figures.py 生成）
data/                数据摘要和出处核对记录（原始 MetaQA 文件不进仓库，可按脚本重新下载）
```

## 环境

- Python 3.12.10，依赖版本固定在 `requirements.txt`。在项目根目录建虚拟环境：`python -m venv .venv`，`.venv\\Scripts\\pip install -r requirements.txt`。
- 实验全部在 CPU 上跑（搜索、GA、检索都不需要显卡），大模型通过 DeepSeek 在线 API 调用。
- 密钥放在仓库之外：新建 `D:\\人工智能论文\\.env`（或用 `--env` 指定别的路径），三行：
  `LLM_BASE_URL=https://api.deepseek.com`、`LLM_MODEL=deepseek-flash`、`LLM_API_KEY=…`。代码只从这个文件读，不把它写进任何结果文件。

运行方式一律是在项目根目录执行 `.venv\\Scripts\\python.exe -I scripts\\<脚本>.py`。

## 数据

- **自建医疗小图谱**：{N['data']['medical']['kg']['n_entities']} 个实体、{N['data']['medical']['kg']['n_triples']} 条三元组、{N['data']['medical']['kg']['n_relations']} 种关系，
  问题由 {len(N['data']['medical']['by_template'])} 个模板实例化得到，共 {N['data']['medical']['n_questions']} 道（train / val / test = {N['data']['medical']['by_split'].get('train')} / {N['data']['medical']['by_split'].get('val')} / {N['data']['medical']['by_split'].get('test')}），
  2 到 4 跳。数据来自本人课程报告 3 的小组项目，整理在 `kgreason/data_medical.py`，`scripts/build_medical.py` 生成问题集。
- **MetaQA**（Zhang 等，AAAI 2018，许可证 CC BY 3.0）：官方只在 Google Drive 发布，本机访问不了，用的是第三方转存的副本，
  19 个数据文件的大小和 git blob 哈希与多个公开仓库里的同名文件一致，核对记录在 `data/metaqa_provenance.json`。
  `scripts/download_metaqa.py` 下载并核对，`scripts/prepare_metaqa.py` 按跳数和问题类型分层抽样（每个跳数 train / val / test = 150 / 100 / 200，种子 20261220）并核对金标关系链。
  知识库 {N['data']['metaqa']['kb']['n_triples']:,} 条三元组、{N['data']['metaqa']['kb']['n_entities']:,} 个实体、{N['data']['metaqa']['kb']['n_relations']} 种关系，抽样 {N['data']['metaqa']['n_sampled_total']} 题。

## 怎么跑

| 步骤 | 命令 | 花钱吗 |
|---|---|---|
| 连通性检查 | `scripts/check_connection.py` | 不花（只列模型） |
| 不调大模型的冒烟 | `scripts/smoke_no_llm.py --dataset medical`、`scripts/preflight_no_api.py` | 不花 |
| GA、不接大模型的基线、案例库 | `scripts/run_full.py --dataset medical --stage ga,baseline,casebase` | 不花 |
| 全量实验（先干跑估量，再加 `--run-llm`） | `scripts/run_full.py --dataset medical --stage calib,main,noise,curve --noise-p 0.1,0.2,0.3,0.5` | 接大模型的四个阶段按量计费 |
| 留出模板实验 | `scripts/run_full.py --dataset medical --stage heldout --run-llm --max-cost 1` | 接大模型的两个系统计费 |
| 账本核对 | `scripts/audit_archive.py --samples 0` | 不花 |
| 汇总论文数字、生成图表 | `scripts/paper_numbers.py`、`scripts/make_figures.py` | 不花 |
| 生成论文 | `scripts/build_paper.py` | 不花 |
| 演示系统 | `scripts/demo.py`，浏览器打开 http://127.0.0.1:8000 | 默认只用内容缓存，不花；打开"现场调用大模型"才计费 |

几点说明：

- 全量实验中途停下（断电、预算、接口报错）后用同一条命令续跑，已完成的题不重做；同样的请求命中内容缓存不会被重复计费。
- 工作日 9:00–12:00、14:00–18:00 是高峰时段，价格减半的时段才是默认运行时段；`run_full.py` 在高峰时段会暂停，`--allow-peak` 才不暂停。
- 每次请求和响应原样追加到 `results/api_archive/<运行名>.jsonl`（不含 Authorization 头），存档是唯一的账本；`scripts/audit_archive.py` 从存档重新汇总调用量、token、费用并做合规检查。
- MetaQA 的文件按问题类型成块排列，取子集一律用 `datasets.canonical_order` 或 `take_stratified`，不要直接取"前 N 个"。

## 结果（测试集）

### 自建医疗小图谱（{D['medical']['baseline_meta']['n_test']} 题）

{table('medical')}

噪声扰动（随机翻转大模型判断，准确率）：

{noise_table('medical')}

标注样本量曲线（校准器只用前 n 道校准问题，Hybrid 的准确率）：

{curve_table('medical')}

### MetaQA（{D['metaqa']['baseline_meta']['n_test']} 题）

{table('metaqa')}

噪声扰动（准确率）：

{noise_table('metaqa')}

标注样本量曲线：

{curve_table('metaqa')}

### 留出模板实验（打分时排除与当前问题同模板的案例）

医疗：

{heldout_table('medical')}

MetaQA：

{heldout_table('metaqa')}

### 接口用量

{cost()}。项目总预算 20 元。

## 演示系统

`scripts/demo.py` 启动后打开 http://127.0.0.1:8000 ：选一个数据集和问题（也可以直接输入问句），选系统，点"运行"，
页面显示答案、推理路径、统计、搜索树和幻觉标记；点搜索树上的节点能看到该节点每个候选组的大模型判断、检索支持度和最终处理。
默认只查本机的内容缓存，不向大模型发请求；"现场调用大模型"开关打开后才真实调用，每次运行有单独的费用上限，页面会显示这一次用了多少次调用、花了多少钱。

## 说明

- 结果是什么就报什么。医疗上不接大模型的 A*-GA 已经很高，大模型、检索和校准的作用主要体现在扩展节点数和抗噪声上；
  MetaQA 上检索筛选会把一部分金标组在问大模型之前筛掉，准确率比只用大模型低，但调用量少得多——论文里都如实写了。
- GitHub 仓库地址在论文里给出；个人信息由本人填写。
"""


def main() -> None:
    path = PROJECT_ROOT / "README.md"
    path.write_text(README, encoding="utf-8")
    print("已写入", path, f"（{len(README)} 字符）")


if __name__ == "__main__":
    main()
