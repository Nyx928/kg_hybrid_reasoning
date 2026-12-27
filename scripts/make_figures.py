"""生成论文里的全部图表（figures/），数字都从 results/ 下的结果文件读进来。

每个数据集一套：GA 收敛曲线、主对比（准确率 / 扩展节点数）、噪声扰动曲线、标注样本量曲线；
留出模板实验（results/full/<数据集>/heldout*.json）跑完后再加一张对比图。哪个结果文件还没有，对应的图就跳过。
图里的中文用黑体，保存为 300 dpi 的 PNG。
用法：python -I scripts/make_figures.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK
    _s.reconfigure(encoding="utf-8")

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.ticker import FixedFormatter, FixedLocator, NullLocator

from kgreason.config import FIGURES_DIR, RESULTS_DIR

FULL = RESULTS_DIR / "full"
DATASETS = ("medical", "metaqa")
DS_NAME = {"medical": "自建医疗小图谱", "metaqa": "MetaQA"}

# 论文里各系统的显示名和颜色：不接大模型的用灰色，接大模型的用蓝色，混合系统用绿色
BASELINE_ORDER = ["BFS", "A*-hand", "A*-GA", "MCTS-hand", "MCTS-GA"]
LLM_ORDER = ["A*-GA+LLM", "A*-GA+LLM+CT", "A*-GA+LLM+Cal", "Hybrid", "MCTS-GA+LLM", "MCTS-Hybrid"]
LABEL = {
    "BFS": "BFS", "A*-hand": "A*-手工", "A*-GA": "A*-GA", "MCTS-hand": "MCTS-手工", "MCTS-GA": "MCTS-GA",
    "A*-GA+LLM": "A*-GA+LLM", "A*-GA+LLM+CT": "A*-GA+LLM+CT", "A*-GA+LLM+Cal": "A*-GA+LLM+Cal", "Hybrid": "Hybrid",
    "MCTS-GA+LLM": "MCTS-GA+LLM", "MCTS-Hybrid": "MCTS-Hybrid",
    "A*-GA+LLM-soft": "A*-GA+LLM-soft", "A*-GA+CT": "A*-GA+CT\n(只用检索筛)",
}
COLOR = {
    "BFS": "#b0b0b0", "A*-hand": "#8c8c8c", "A*-GA": "#595959", "MCTS-hand": "#8c8c8c", "MCTS-GA": "#595959",
    "A*-GA+LLM": "#4c78a8", "A*-GA+LLM+CT": "#72a0c8", "A*-GA+LLM+Cal": "#9cc0dc", "Hybrid": "#2e8b57",
    "MCTS-GA+LLM": "#4c78a8", "MCTS-Hybrid": "#2e8b57", "A*-GA+LLM-soft": "#c8d9e8",
}
NOISE_ORDER = ["A*-GA+LLM", "A*-GA+LLM+CT", "Hybrid"]
NOISE_LABEL = {"A*-GA+LLM": "A*-GA+LLM", "A*-GA+LLM+CT": "A*-GA+LLM+检索（只当筛子）", "Hybrid": "Hybrid"}
NOISE_COLOR = {"A*-GA+LLM": "#4c78a8", "A*-GA+LLM+CT": "#d97706", "Hybrid": "#2e8b57"}
NOISE_MARKER = {"A*-GA+LLM": "o", "A*-GA+LLM+CT": "s", "Hybrid": "^"}

plt.rcParams.update({
    "font.sans-serif": ["SimHei", "Microsoft YaHei"], "axes.unicode_minus": False, "font.size": 10,
    "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 120, "savefig.dpi": 300,
    "axes.grid": True, "grid.alpha": 0.25, "grid.linestyle": "--",
})


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def acc_of(summary: dict) -> tuple[float, float]:
    """MCTS 的系统报 均值±标准差，其他系统只有准确率。"""
    if "acc_mean" in summary:
        return summary["acc_mean"], summary["acc_std"]
    return summary["accuracy"], 0.0


def fig_ga() -> str | None:
    gas = {ds: read(FULL / ds / "ga.json") for ds in DATASETS}
    if not any(gas.values()):
        return None
    fig, axes = plt.subplots(1, len([g for g in gas.values() if g]), figsize=(6.3, 3.0), squeeze=False)
    for ax, ds in zip(axes[0], [d for d in DATASETS if gas[d]]):
        g = gas[ds]
        hist = g["history"]
        ax.plot([h["gen"] for h in hist], [h["best"] for h in hist], marker="o", ms=3.5, color="#4c78a8", label="每代最优适应度")
        ax.plot([h["gen"] for h in hist], [h["mean"] for h in hist], color="#b0b0b0", lw=1, label="每代平均适应度")
        ax.axhline(g["hand_fitness"], color="#d62728", ls="--", lw=1,
                   label=f"手工权重（val 准确率 {g['hand_info']['accuracy']:.3f}）")
        ax.set_title(f"{DS_NAME[ds]}：验证集 {g['n_val']} 题，种群 {g['pop_size']}×{g['generations']} 代", fontsize=9.5)
        ax.set_xlabel("代数")
        ax.set_ylabel("适应度")
        ax.set_ylim(min(h["mean"] for h in hist) - 3, max(h["best"] for h in hist) + 3)
        ax.legend(fontsize=8, frameon=False, loc="lower right")
    fig.tight_layout()
    return save(fig, "fig_ga_convergence")


def fig_main() -> str | None:
    """主对比：上排准确率，下排平均扩展节点数。不接大模型的五个系统（来自 baseline.json）和接大模型的六个系统（main.json）画在一起。"""
    data = {}
    for ds in DATASETS:
        b, m = read(FULL / ds / "baseline.json"), read(FULL / ds / "main.json")
        if b and m and not any(r.get("n_pending") or r["stopped"].get("budget") or r["stopped"].get("error")
                               for r in list(b["systems"].values()) + list(m["systems"].values())):
            data[ds] = (b, m)
    if not data:
        return None
    fig, axes = plt.subplots(2, len(data), figsize=(7.2, 4.9), squeeze=False, sharex="col")
    for col, (ds, (b, m)) in enumerate(data.items()):
        names = BASELINE_ORDER + LLM_ORDER
        accs = [acc_of(b["systems"][n]["summary"]) for n in BASELINE_ORDER] + [acc_of(m["systems"][n]["summary"]) for n in LLM_ORDER]
        exps = [b["systems"][n]["summary"]["avg_expanded"] for n in BASELINE_ORDER] + \
               [m["systems"][n]["summary"]["avg_expanded"] for n in LLM_ORDER]
        x = range(len(names))
        ax = axes[0][col]
        ax.bar(x, [a for a, _ in accs], color=[COLOR[n] for n in names], yerr=[s for _, s in accs], capsize=2, error_kw={"lw": 0.8})
        for xi, (a, _) in zip(x, accs):
            ax.text(xi, a + 0.015, f"{a:.3f}", ha="center", va="bottom", fontsize=6.5, rotation=90)
        ax.set_ylim(0, 1.18)
        ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
        ax.set_title(f"{DS_NAME[ds]}（测试集 {b['n_test']} 题）", fontsize=10)
        if col == 0:
            ax.set_ylabel("准确率")
        ax = axes[1][col]
        ax.bar(x, exps, color=[COLOR[n] for n in names])
        for xi, e in zip(x, exps):
            ax.text(xi, e, f"{e:.1f}", ha="center", va="bottom", fontsize=7)
        ax.set_yscale("log")
        ax.set_yticks([1, 2, 5, 10, 20, 50, 100, 300])
        ax.set_yticklabels(["1", "2", "5", "10", "20", "50", "100", "300"])
        ax.minorticks_off()
        ax.set_xticks(list(x))
        ax.set_xticklabels([LABEL[n] for n in names], fontsize=7, rotation=45, ha="right", rotation_mode="anchor")
        if col == 0:
            ax.set_ylabel("平均扩展节点数（对数）")
    fig.tight_layout()
    return save(fig, "fig_main_comparison")


def fig_noise() -> str | None:
    noises = {ds: read(FULL / ds / "noise.json") for ds in DATASETS}
    noises = {ds: n for ds, n in noises.items() if n}
    if not noises:
        return None
    fig, axes = plt.subplots(1, len(noises), figsize=(6.3, 2.9), squeeze=False)
    for ax, (ds, n) in zip(axes[0], noises.items()):
        ps = n["noise_p"]
        for name in NOISE_ORDER:
            if name not in n["systems"][str(ps[0])]:
                continue
            ys = [n["systems"][str(p)][name]["summary"]["accuracy"] for p in ps]
            ax.plot(ps, ys, marker=NOISE_MARKER[name], color=NOISE_COLOR[name], label=NOISE_LABEL[name])
        ax.set_xticks(ps)
        ax.set_xlabel("大模型判断被随机翻转的概率 p")
        ax.set_ylim(0, 1.05)
        ax.set_title(f"{DS_NAME[ds]}（{n['n_questions']} 题）", fontsize=10)
    axes[0][0].set_ylabel("准确率")
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=7.5, frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    return save(fig, "fig_noise_robustness")


def fig_curve() -> str | None:
    curves = {ds: read(FULL / ds / "curve.json") for ds in DATASETS}
    curves = {ds: c for ds, c in curves.items() if c}
    if not curves:
        return None
    fig, axes = plt.subplots(1, len(curves), figsize=(6.3, 2.9), squeeze=False)
    for ax, (ds, c) in zip(axes[0], curves.items()):
        ns = sorted(int(k) for k in c["systems"])
        ys = [c["systems"][str(k)]["summary"]["accuracy"] for k in ns]
        ax.plot(ns, ys, marker="o", color="#2e8b57")
        for k, y in zip(ns, ys):
            ax.annotate(f"{y:.3f}", (k, y), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=8)
        ax.set_xscale("log")
        ax.xaxis.set_major_locator(FixedLocator(ns))
        ax.xaxis.set_major_formatter(FixedFormatter([str(k) for k in ns]))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.set_xlabel("拟合校准器用的标注问题数 n（对数）")
        ax.set_ylim(min(ys) - 0.05 if ys else 0, 1.05)
        ax.set_title(f"{DS_NAME[ds]}（Hybrid，{c['n_questions']} 题）", fontsize=10)
    axes[0][0].set_ylabel("准确率")
    fig.tight_layout()
    return save(fig, "fig_calibration_curve")


def fig_heldout() -> str | None:
    """留出模板实验：同一系统"用全部案例"和"排除同模板案例"两种检索的准确率。虚线是不接检索的对照系统。"""
    hs = {ds: read(FULL / ds / "heldout.json") for ds in DATASETS}
    hs = {ds: h for ds, h in hs.items() if h}
    if not hs:
        return None
    fig, axes = plt.subplots(1, len(hs), figsize=(6.3, 3.0), squeeze=False)
    for ax, (ds, h) in zip(axes[0], hs.items()):
        base = read(FULL / ds / "baseline.json")
        main = read(FULL / ds / "main.json")
        systems = h["systems"]                      # {系统名: {"normal": {...}, "heldout": {...}}}
        names = [n for n in ("A*-GA+CT", "A*-GA+LLM+CT", "Hybrid") if n in systems]
        x = range(len(names))
        w = 0.38
        normal = [systems[n]["normal"]["summary"]["accuracy"] for n in names]
        held = [systems[n]["heldout"]["summary"]["accuracy"] for n in names]
        ax.bar([xi - w / 2 for xi in x], normal, w, color="#4c78a8", label="用全部案例")
        ax.bar([xi + w / 2 for xi in x], held, w, color="#d97706", label="排除同模板案例")
        for xi, a, b in zip(x, normal, held):
            ax.text(xi - w / 2, a + 0.01, f"{a:.3f}", ha="center", fontsize=7)
            ax.text(xi + w / 2, b + 0.01, f"{b:.3f}", ha="center", fontsize=7)
        if base:
            ax.axhline(base["systems"]["A*-GA"]["summary"]["accuracy"], color="#595959", ls="--", lw=0.9, label="A*-GA（不接检索、不接大模型）")
        if main:
            ax.axhline(main["systems"]["A*-GA+LLM"]["summary"]["accuracy"], color="#2e8b57", ls=":", lw=1.0, label="A*-GA+LLM（不接检索）")
        ax.set_xticks(list(x))
        ax.set_xticklabels([LABEL.get(n, n) for n in names], fontsize=8)
        ax.set_ylim(0, 1.12)
        ax.set_title(f"{DS_NAME[ds]}（{h['n_test']} 题）", fontsize=10)
    axes[0][0].set_ylabel("准确率")
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=7.5, frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    return save(fig, "fig_heldout_template")


def fig_framework() -> str | None:
    """框架示意图：搜索层、优化层、大模型引导和两个抑制模块之间的关系。用色块和箭头画，不依赖实验结果。
    实线箭头是数据流，虚线箭头是参数或判断的传递。"""
    fig, ax = plt.subplots(figsize=(6.3, 4.4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 7.2)
    ax.axis("off")
    ax.grid(False)

    def box(x, y, w, h, text, fc, fs=9):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", fc=fc, ec="#444444", lw=0.9))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, linespacing=1.4)

    def arrow(x1, y1, x2, y2, style="-|>", ls="-", color="#444444"):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=10, lw=0.9, color=color, ls=ls))

    def note(x, y, text, fs=7.5, ha="center"):
        ax.text(x, y, text, fontsize=fs, color="#444444", ha=ha, va="center", linespacing=1.3)

    # 主干从左到右：问题 -> 搜索层 -> 输出
    box(0.2, 3.9, 2.5, 0.9, "问题 + 知识图谱", "#eeeeee")
    box(3.7, 3.9, 2.8, 0.9, "搜索层\nA* 型最佳优先 / MCTS", "#c9dcee")
    box(7.4, 3.775, 2.4, 1.15, "输出\n答案、推理路径、\n搜索树、幻觉标记", "#eeeeee", fs=8.5)
    arrow(2.7, 4.35, 3.7, 4.35)
    arrow(6.5, 4.35, 7.4, 4.35)
    # 优化层在上面，给搜索层提供先验权重
    box(3.7, 6.1, 2.8, 0.9, "优化层\n遗传算法调先验权重 θ", "#e3e3e3")
    arrow(5.1, 6.1, 5.1, 4.8, style="<|-|>", ls="--")
    note(5.55, 5.45, "θ", 8.5, ha="left")
    # 搜索层每展开一个节点，把候选动作组交给判断器
    box(3.7, 1.8, 2.8, 0.9, "候选动作组判断\n筛掉、放行、打幻觉标记", "#fde9c9", fs=8.5)
    arrow(4.6, 3.9, 4.6, 2.7, style="<|-|>")
    note(4.95, 3.3, "展开节点时\n判断候选组", 7.5, ha="left")
    # 判断器的三个来源
    box(0.2, 1.675, 2.5, 1.15, "大模型语义引导\n逐组判“合法 / 不合法”\n并给分数", "#f5d9a8", fs=8.5)
    arrow(2.7, 2.25, 3.7, 2.25)
    box(7.4, 1.8, 2.4, 0.9, "对比式检索\n相似案例的支持度", "#d8ecd0", fs=8.5)
    arrow(7.4, 2.25, 6.5, 2.25)
    box(3.7, 0.0, 2.8, 0.9, "小样本特征校准\n均值校准、融合权重", "#d8ecd0", fs=8.5)
    arrow(5.8, 0.9, 5.8, 1.8, ls="--")
    note(6.15, 1.35, "校准后的分数和权重", 7.5, ha="left")
    return save(fig, "fig_framework")


def save(fig, name: str) -> str:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURES_DIR / f"{name}.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return str(path.relative_to(RESULTS_DIR.parent)).replace("\\", "/")


def main() -> None:
    made = []
    for fn in (fig_framework, fig_ga, fig_main, fig_noise, fig_curve, fig_heldout):
        p = fn()
        print(f"  {fn.__name__:14s} -> {p or '（结果文件不全，跳过）'}")
        if p:
            made.append(p)
    print(f"共生成 {len(made)} 张图，在 {FIGURES_DIR}")


if __name__ == "__main__":
    main()
