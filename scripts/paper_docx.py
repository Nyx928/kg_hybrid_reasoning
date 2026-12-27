"""论文 docx 的排版工具。以课程模板文件为底：封面原样保留，删掉样例正文后按下面的约定重新排版正文。

  正文    宋体小四（12 磅），1.5 倍行距，首行缩进 2 字符，两端对齐；西文和数字 Times New Roman
  标题    一级（一、二、…）黑体四号，二级（2.1、2.2…）黑体小四；论文题目黑体小二居中
  图表    居中，带编号和说明（图1、表1…），说明用宋体五号；表格用三线表，表内文字宋体五号
  参考文献 宋体五号
用法：由 scripts/build_paper.py 调用；单独运行时生成一个排版样例，用来检查格式。
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for _s in (sys.stdout, sys.stderr):        # Windows 控制台默认 GBK
    _s.reconfigure(encoding="utf-8")

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BODY_EA, BODY_LATIN, HEAD_EA = "宋体", "Times New Roman", "黑体"
BODY_PT, SMALL_PT, HEAD1_PT, HEAD2_PT, TITLE_PT = 12.0, 10.5, 14.0, 12.0, 18.0


# ---------- 字体 ----------

def set_run_font(run, *, ea: str = BODY_EA, latin: str = BODY_LATIN, size: float = BODY_PT, bold: bool | None = None,
                 italic: bool | None = None) -> None:
    run.font.size = Pt(size)
    run.font.name = latin
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for k in ("w:ascii", "w:hAnsi", "w:cs"):
        rfonts.set(qn(k), latin)
    rfonts.set(qn("w:eastAsia"), ea)


def _fmt(p, *, align=None, line=1.5, before=0.0, after=0.0, first_chars=0, keep_next=False):
    pf = p.paragraph_format
    pf.line_spacing = line
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    if align is not None:
        p.alignment = align
    if keep_next:
        pf.keep_with_next = True
    if first_chars:
        ppr = p._element.get_or_add_pPr()
        ind = ppr.find(qn("w:ind"))
        if ind is None:
            ind = OxmlElement("w:ind")
            ppr.append(ind)
        ind.set(qn("w:firstLineChars"), str(first_chars * 100))
        ind.set(qn("w:firstLine"), str(int(first_chars * BODY_PT * 20)))
    return p


# ---------- 以模板为底 ----------

def open_template(template: Path, title: str) -> tuple[Document, object]:
    """打开模板，保留封面（到"注意：拟投期刊"那一行为止），删掉样例正文。封面上的题目换成 title，
    删掉"（模版格式）"一行。返回 (文档, 正文之后用来插入新段落的锚点段落)。"""
    doc = Document(str(template))
    body = doc.element.body
    paras = doc.paragraphs
    cut = next(i for i, p in enumerate(paras) if p.text.startswith("注意：拟投期刊"))
    cover = paras[: cut + 1]
    title_p = next(p for p in cover if p.runs and p.runs[0].font.size and p.runs[0].font.size.pt == 22.0)
    for r in title_p.runs[1:]:
        r._element.getparent().remove(r._element)
    title_p.runs[0].text = title
    sample = next(p for p in cover if "模版格式" in p.text)
    sample._element.getparent().remove(sample._element)
    for p in paras[cut + 1:]:                 # 样例正文全部删掉
        p._element.getparent().remove(p._element)
    for t in list(doc.tables):                # 模板里的样例表格也删掉
        t._element.getparent().remove(t._element)
    # 最后一个 sectPr（页面设置）留在 body 末尾；新段落插在它前面
    anchor = cover[-1]._element
    return doc, anchor


class Writer:
    """往文档里按顺序追加段落、图、表。新内容都插在页面设置（sectPr）之前。"""

    def __init__(self, doc: Document, anchor) -> None:
        self.doc = doc
        self.anchor = anchor
        self.n_fig = 0
        self.n_tab = 0

    def _append(self, el):
        self.anchor.addnext(el)
        self.anchor = el
        return el

    def _para(self, text="", *, ea=BODY_EA, latin=BODY_LATIN, size=BODY_PT, bold=None, **fmt):
        p = self.doc.add_paragraph()
        self._append(p._element)
        _fmt(p, **fmt)
        if text:
            set_run_font(p.add_run(text), ea=ea, latin=latin, size=size, bold=bold)
        return p

    # ---------- 标题 ----------

    def title(self, text: str):
        return self._para(text, ea=HEAD_EA, latin=HEAD_EA, size=TITLE_PT, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER,
                          line=1.5, after=6)

    def authors(self, text: str):
        return self._para(text, size=14.0, align=WD_ALIGN_PARAGRAPH.CENTER, line=1.5, after=12)

    def h1(self, text: str):
        return self._para(text, ea=HEAD_EA, latin=HEAD_EA, size=HEAD1_PT, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT,
                          before=12, after=6, keep_next=True)

    def h2(self, text: str):
        return self._para(text, ea=HEAD_EA, latin=HEAD_EA, size=HEAD2_PT, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT,
                          before=6, after=3, keep_next=True)

    def abstract_label(self, text: str = "摘  要"):
        return self._para(text, ea=HEAD_EA, latin=HEAD_EA, size=BODY_PT, bold=False, before=6, after=3, keep_next=True)

    # ---------- 正文 ----------

    def p(self, text: str, indent: bool = True):
        """正文段落。text 里用 **…** 包起来的部分加粗。"""
        para = self._para("", align=WD_ALIGN_PARAGRAPH.JUSTIFY, first_chars=2 if indent else 0)
        parts = text.split("**")
        for i, part in enumerate(parts):
            if part:
                set_run_font(para.add_run(part), bold=(True if i % 2 else None))
        return para

    def keywords(self, text: str):
        return self._para(text, align=WD_ALIGN_PARAGRAPH.LEFT, before=6, after=6)

    def ref(self, text: str):
        """参考文献条目：五号，悬挂缩进。"""
        para = self._para("", size=SMALL_PT, align=WD_ALIGN_PARAGRAPH.LEFT, line=1.25, after=2)
        ppr = para._element.get_or_add_pPr()
        ind = OxmlElement("w:ind")
        ind.set(qn("w:left"), "480")
        ind.set(qn("w:hanging"), "480")
        ppr.append(ind)
        set_run_font(para.add_run(text), size=SMALL_PT)
        return para

    def plain(self, text: str, size: float = BODY_PT, align=None, bold=None, before=0.0, after=0.0):
        return self._para(text, size=size, align=align, bold=bold, before=before, after=after)

    # ---------- 图和表 ----------

    def figure(self, path: Path, caption: str, width_cm: float = 14.0):
        self.n_fig += 1
        pic = self._para("", align=WD_ALIGN_PARAGRAPH.CENTER, line=1.0, before=6, after=3, keep_next=True)
        pic.add_run().add_picture(str(path), width=Cm(width_cm))
        return self._para(f"图{self.n_fig}  {caption}", size=SMALL_PT, align=WD_ALIGN_PARAGRAPH.CENTER, line=1.0, after=8)

    def table(self, caption: str, header: list[str], rows: list[list[str]], col_widths_cm: list[float] | None = None,
              font_pt: float = SMALL_PT, align_first_left: bool = True):
        self.n_tab += 1
        self._para(f"表{self.n_tab}  {caption}", size=SMALL_PT, align=WD_ALIGN_PARAGRAPH.CENTER, line=1.0, before=8,
                   after=3, keep_next=True)
        t = self.doc.add_table(rows=1 + len(rows), cols=len(header))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = not bool(col_widths_cm)         # 给定列宽时用固定布局，否则 LibreOffice/Word 会按内容重新分配列宽
        self._append(t._element)
        _three_line_borders(t)
        for j, h in enumerate(header):
            cell = t.rows[0].cells[j]
            cell.text = ""
            lines = str(h).split("\n")
            para = cell.paragraphs[0]
            for k, line in enumerate(lines):
                if k:
                    para.add_run().add_break()
                set_run_font(para.add_run(line), size=font_pt, bold=True)
            _fmt(para, align=WD_ALIGN_PARAGRAPH.CENTER, line=1.0)
        for i, row in enumerate(rows, 1):
            for j, v in enumerate(row):
                cell = t.rows[i].cells[j]
                cell.text = ""
                al = WD_ALIGN_PARAGRAPH.LEFT if (j == 0 and align_first_left) else WD_ALIGN_PARAGRAPH.CENTER
                set_run_font(cell.paragraphs[0].add_run(str(v)), size=font_pt)
                _fmt(cell.paragraphs[0], align=al, line=1.0)
        if col_widths_cm:
            for j, w in enumerate(col_widths_cm):
                t.columns[j].width = Cm(w)
                for r in t.rows:
                    r.cells[j].width = Cm(w)
                # 列宽之外再写一遍网格列宽，LibreOffice 以 tblGrid 为准
                grid_cols = t._element.tblGrid.findall(qn("w:gridCol"))
                if j < len(grid_cols):
                    grid_cols[j].set(qn("w:w"), str(int(w * 567)))
        _row_layout(t)
        self._para("", size=SMALL_PT, line=1.0, after=6)
        return t


# ---------- 表格的边线 ----------

def _three_line_borders(t) -> None:
    """三线表：顶线、底线 1.5 磅，表头下线 0.75 磅，没有竖线。"""
    tbl_pr = t._element.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge, sz in (("top", 12), ("bottom", 12), ("insideH", 0), ("left", 0), ("right", 0), ("insideV", 0)):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single" if sz else "nil")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tbl_pr.append(borders)
    hdr = t.rows[0]._element.get_or_add_trPr()
    hdr.append(OxmlElement("w:tblHeader"))
    for c in t.rows[0].cells:                  # 表头下线
        tc_pr = c._element.get_or_add_tcPr()
        b = OxmlElement("w:tcBorders")
        el = OxmlElement("w:bottom")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "6")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        b.append(el)
        tc_pr.append(b)


def _row_layout(t) -> None:
    """每一行都不跨页拆开；除最后一行外都“与下段同页”，让整张表尽量排在同一页。"""
    for i, row in enumerate(t.rows):
        tr_pr = row._element.get_or_add_trPr()
        if tr_pr.find(qn("w:cantSplit")) is None:
            tr_pr.append(OxmlElement("w:cantSplit"))
        if i < len(t.rows) - 1:
            for c in row.cells:
                for p in c.paragraphs:
                    p.paragraph_format.keep_with_next = True


# ---------- 排版样例 ----------

def sample(template: Path, fig: Path, out: Path) -> None:
    doc, anchor = open_template(template, "面向知识图谱多跳推理的混合推理框架（排版样例）")
    w = Writer(doc, anchor)
    w.title("面向知识图谱多跳推理的混合推理框架（排版样例）")
    w.authors("［姓名］（王美华，通讯作者，wangmeihua@scau.edu.cn）")
    w.abstract_label()
    w.p("这是摘要段落的排版样例。正文里的西文和数字，例如 A* 段搜索、MCTS、Hits@1 = 0.952，应当用 Times New Roman；汉字用宋体小四。"
        "行距是 1.5 倍，首行缩进两个字符，两端对齐。")
    w.keywords("关键词：知识图谱；多跳推理；启发式搜索；遗传算法；大模型；幻觉抑制")
    w.h1("一、背景与目标")
    w.p("一级标题用黑体四号。这一段是正文，用来检查首行缩进、行距和字体。**加粗的片段**只在少数地方使用。")
    w.h2("1.1 小节标题")
    w.p("二级标题用黑体小四。下面是一张图和一张三线表。")
    w.figure(fig, "框架示意图（排版样例）")
    w.table("主对比结果（排版样例，数字来自结果文件）", ["系统", "准确率", "平均扩展节点数"],
            [["BFS", "0.532", "47.5"], ["A*-GA", "0.952", "14.1"], ["Hybrid", "1.000", "5.0"]], col_widths_cm=[5, 4, 4.5])
    w.p("表格之后继续写正文。")
    w.h1("参考文献")
    w.ref("Zhang Y, Dai H, Kozareva Z, et al. Variational reasoning for question answering with knowledge graph[C]//Proceedings of the AAAI Conference on Artificial Intelligence. 2018, 32(1).")
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    print("已写入", out)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    sample(root.parent / "2 期末课程论文模版.docx", root / "figures" / "fig_framework.png",
           root / "results" / "paper" / "layout_sample.docx")
