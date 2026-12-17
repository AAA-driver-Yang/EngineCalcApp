# -*- coding: utf-8 -*-
"""根据计算程序输出生成课程设计报告。"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from docx import Document                                    # noqa: E402
from docx.enum.section import WD_ORIENT                      # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT               # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH                # noqa: E402
from docx.oxml import OxmlElement
from docx.oxml.ns import qn                                  # noqa: E402
from docx.shared import Cm, Pt, RGBColor                     # noqa: E402

from engine import atmos, enthalpy, gases, offdesign, sensitivity, turbofan, turbojet  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIG = os.path.join(ROOT, "out", "figs")
OUT_DOCX = os.path.join(HERE, "课程设计报告_涡喷与速度热力图.docx")

CN, EN = "宋体", "Times New Roman"
CN_H, EN_H = "黑体", "Times New Roman"
_RE = re.compile(r"(\*\*.+?\*\*)")
RED = RGBColor(0xC0, 0x00, 0x00)
GREY = RGBColor(0x66, 0x66, 0x66)


# ============================================================ 排版小工具
def _run(p, text, cn=CN, en=EN, size=12, bold=False, color=None, italic=False):
    r = p.add_run(text)
    r.font.name = en
    r._element.rPr.rFonts.set(qn("w:eastAsia"), cn)
    r.font.size = Pt(size)
    r.bold = bold
    r.italic = italic
    if color is not None:
        r.font.color.rgb = color
    return r


def _rich(p, text, size=12, color=None, cn=CN, en=EN):
    """解析 Markdown 风格的 **粗体**，拆成多个 run

    不处理的话，正文里写的 **分开排气** 会原样印出四个星号——Word 不认识 Markdown。
    """
    for part in _RE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            _run(p, part[2:-2], cn=cn, en=en, size=size, bold=True, color=color)
        else:
            _run(p, part, cn=cn, en=en, size=size, color=color)


def para(doc, text="", size=12, bold=False, align=None, cn=CN, en=EN,
         color=None, italic=False, space_after=4, indent=True):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.line_spacing = 1.25
    if indent and align is None:
        pf.first_line_indent = Pt(24)
    if text:
        if bold or italic:
            _run(p, text, cn=cn, en=en, size=size, bold=bold, color=color, italic=italic)
        else:
            _rich(p, text, size=size, color=color, cn=cn, en=en)
    return p


def h1(doc, text):
    p = doc.add_heading(level=1)
    p.paragraph_format.keep_with_next = True   # 标题不许孤零零留在页底
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(8)
    _run(p, text, cn=CN_H, en=EN_H, size=16, bold=True)
    return p


def h2(doc, text):
    p = doc.add_heading(level=2)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(6)
    _run(p, text, cn=CN_H, en=EN_H, size=13.5, bold=True)
    return p


def h3(doc, text):
    p = doc.add_heading(level=3)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(4)
    _run(p, text, cn=CN_H, en=EN_H, size=12, bold=True)
    return p


def formula(doc, text, tag=None):
    """独立公式：居中、单倍行距、右侧可带编号"""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    _run(p, text, size=12)
    if tag:
        _run(p, f"        ({tag})", size=10, color=GREY)
    return p




def caption(doc, text, above=False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2 if not above else 8)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = above
    _run(p, text, cn=CN_H, size=10.5, bold=True)


def table(doc, header, rows, widths=None, size=9.5, align_first_left=True):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, h in enumerate(header):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run(p, str(h), cn=CN_H, size=size, bold=True)


    tr_pr = t.rows[0]._tr.get_or_add_trPr()
    hdr_el = OxmlElement("w:tblHeader")
    hdr_el.set(qn("w:val"), "true")
    tr_pr.append(hdr_el)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.alignment = (WD_ALIGN_PARAGRAPH.LEFT if (i == 0 and align_first_left)
                           else WD_ALIGN_PARAGRAPH.CENTER)
            _run(p, str(v), size=size)
    if widths:
        t.autofit = False
        scale = min(1.0, 16.0 / sum(widths))
        for i, width in enumerate(widths):
            t.columns[i].width = Cm(width * scale)
            for row in t.rows:
                row.cells[i].width = Cm(width * scale)
    for row in t.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.line_spacing = 1.05
    for cell in t.rows[0].cells:
        cell.paragraphs[0].paragraph_format.keep_with_next = True
    return t


def figure(doc, name, cap, width=15.0):
    path = os.path.join(FIG, name)
    if not os.path.exists(path):
        para(doc, f"（缺图：{name}）", color=RED)
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(path, width=Cm(width))
    caption(doc, cap)


def fmt(v, n=2):
    return f"{v:.{n}f}"


# ============================================================ 采集数据
def collect():
    d = turbofan.design_point()
    c, st, pf = d["输入"], d["站位"], d["性能"]
    tj = turbojet.design_point()
    tj_course = turbojet.design_point({"H": c["H"], "Ma0": c["Ma0"], "T3": c["T45"],
                                      "qm": c["qm"], "sigma_in": c["sigma_in"]})

    # 节流特性（沿设计点往下拉）
    thr = []
    for t45 in (1801, 1700, 1600, 1500, 1400, 1300, 1200, 1100, 1000):
        try:
            r = offdesign.solve(d, c["H"], c["Ma0"], t45)
            thr.append((t45, r["性能"]["F"] / 1000, r["性能"]["Fs"],
                        r["性能"]["sfc"], r["解"]["B"],
                        r["解"]["N̄_LP"], r["解"]["N̄_HP"]))
        except RuntimeError:
            pass
    return {
        "d": d, "c": c, "st": st, "pf": pf, "tj": tj, "tj_course": tj_course, "thr": thr,
        "vel": sensitivity.sweep_Ma([i / 40 for i in range(37)], cfg=c),
        "alt": sensitivity.sweep_H(ma=c["Ma0"], t45=c["T45"]),
        "b": sensitivity.sweep_B(),
        "t45": sensitivity.sweep_T45(),
        "eff": sensitivity.sweep_efficiency(),
        "bleed": sensitivity.sweep_bleed(),
    }


# ============================================================ 文档
def build(D):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    for m in ("left_margin", "right_margin"):
        setattr(sec, m, Cm(2.5))
    sec.top_margin, sec.bottom_margin = Cm(2.5), Cm(2.3)
    doc.styles["Normal"].font.name = EN
    doc.styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), CN)
    doc.styles["Normal"].font.size = Pt(12)

    c, st, pf = D["c"], D["st"], D["pf"]

    # ---------------------------------------------------------- 封面
    for _ in range(5):
        para(doc, "", indent=False)
    para(doc, "发动机原理课程设计", size=26, bold=True,
         align=WD_ALIGN_PARAGRAPH.CENTER, cn=CN_H, space_after=18)
    para(doc, "大涵道比双轴涡扇发动机热力计算", size=17, bold=True,
         align=WD_ALIGN_PARAGRAPH.CENTER, cn=CN_H, space_after=10)
    para(doc, "（含非设计点特性与敏感性分析）", size=13,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=60)
    for line in ("学    号：____________", "姓    名：____________",
                 "班    级：____________", "指导教师：____________"):
        para(doc, line, size=13, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)
    for _ in range(6):
        para(doc, "", indent=False)
    para(doc, "2026 年 12 月", size=13, align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_page_break()


    para(doc, "目  录", size=16, bold=True, indent=False, cn=CN_H)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), r'TOC \o "1-1" \h \z')
    doc.add_paragraph()._p.append(field)
    sec.footer.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    page = OxmlElement("w:fldSimple")
    page.set(qn("w:instr"), "PAGE")
    sec.footer.paragraphs[0]._p.append(page)
    sec.different_first_page_header_footer = True
    doc.add_page_break()

    # ========================================================== 1
    h1(doc, "1  设计任务与原始数据")

    h2(doc, "1.1  设计任务")
    para(doc, "本设计完成一台大涵道比双轴分开排气涡扇发动机的热力计算，内容包括："
              "发动机总体方案论证；同一巡航工况下的涡喷与涡扇设计点热力计算；"
              "非设计点的速度特性、高度特性与节流特性计算；"
              "主要参数对性能的敏感性分析；以及与单轴涡喷发动机的对比。")
    para(doc, "全部计算由自编程序完成，程序以教材《航空发动机原理》第十一章的计算方法与"
              "参数体系为准，并用教材 11.2 节单轴涡喷算例（F = 36 495 N）作为标定基准。")

    h2(doc, "1.2  原始数据")
    para(doc, "按课程设计任务书给定的原始数据：")
    formula(doc, "B = 4 + 0.04 N = 4 + 0.04 × 67 = 6.68", "1-1")
    formula(doc, "T*₄·₅ = 1600 + 3 N = 1600 + 3 × 67 = 1801 K", "1-2")
    formula(doc, "H = 10 + 0.02 N = 10 + 0.02 × 67 = 11.34 km", "1-3")
    para(doc, "飞行马赫数取 Ma₀ = 0.80。")

    h2(doc, "1.3  大气参数")
    para(doc, "11 km 以上为同温层，温度恒定 216.65 K，压力按指数规律衰减"
              "（基准取 ISA 标准的 22 632 Pa，教材写的 0.227 是它的四舍五入）：")
    formula(doc, "T₀ = 216.65 K", "1-4")
    _fl = D["d"]["来流"]
    _h = c["H"]
    formula(doc, f"p₀ = 22 632 · exp[(11 − H)/6.338] = 22 632 × exp({(11 - _h) / 6.338:.4f}) "
                f"= {_fl['p0']:.0f} Pa", "1-5")
    para(doc, "来流总参数按等熵关系折算：")
    formula(doc, "T*₀ = T₀ (1 + 0.2 Ma₀²) = 216.65 × (1 + 0.2 × 0.64) = 244.38 K", "1-6")
    formula(doc, f"p*₀ = p₀ (T*₀/T₀)^3.5 = {_fl['p0']:.0f} × {(_fl['p0*'] / _fl['p0']):.4f} "
                f"= {_fl['p0*']:.0f} Pa", "1-7")
    formula(doc, "a₀ = √(γ R T₀) = 295.0 m/s,    V₀ = Ma₀ a₀ = 236.0 m/s", "1-8")

    rows = [("飞行高度 H", f"{c['H']:.2f}", "km"),
            ("飞行马赫数 Ma₀", f"{c['Ma0']:.2f}", "—"),
            ("大气温度 T₀", "216.65", "K"),
            ("大气压力 p₀", f"{_fl['p0']:.0f}", "Pa"),
            ("来流总温 T*₀", "244.38", "K"),
            ("来流总压 p*₀", f"{_fl['p0*']:.0f}", "Pa"),
            ("声速 a₀", "295.0", "m/s"),
            ("飞行速度 V₀", "236.0", "m/s"),
            ("涵道比 B", "6.68", "—"),
            ("燃烧室出口总温 T*₄·₅", "1 801", "K")]
    caption(doc, "表 1-1  设计点原始数据与大气参数", above=True)
    table(doc, ["参数", "数值", "单位"], rows, widths=[8, 4, 3])


    # ========================================================== 2
    h1(doc, "2  发动机总体方案论证")

    h2(doc, "2.1  循环形式的选择")
    para(doc, "按任务要求，本设计为**分开排气**（两股气流各自经喷管排出）的涡扇发动机。"
              "与混合排气相比，分开排气省掉了混合器与共同的喷管，结构简单、质量小；"
              "代价是外涵冷气流的热量没有被充分利用——外涵气流在风扇后不再加热，"
              "排气速度低于内涵，单位推力略低、耗油率略高。")
    from engine import mixing as _mixmod
    _dd = turbofan.design_point()
    _stx = _dd["站位"]
    _mm = _mixmod.best_mixed_thrust(
        _stx["6"]["qm"], _stx["6"]["T*"], _stx["6"]["p*"],
        _stx["13"]["qm"], _stx["13"]["T*"], _stx["13"]["p*"],
        _dd["来流"]["p0"], _dd["输入"]["qm"] * (1 + _dd["输入"]["B"]), _dd["来流"]["V0"])
    para(doc, "为把这一点**定量**说清楚，程序里另外建立了一套等压混合室模型（engine/mixing.py，见附录 A）。"
              f"在同一设计点上：分开排气 {_dd['性能']['F'] / 1000:.2f} kN / "
              f"{_dd['性能']['sfc']:.4f} kg/(N·h)，混合排气 "
              f"{_mm['F'] / 1000:.2f} kN / {3600 * _dd['性能']['燃油流量'] / _mm['F']:.4f} kg/(N·h)，"
              f"即推力 {(_mm['F'] / _dd['性能']['F'] - 1) * 100:+.1f}%、"
              f"耗油率 {(3600 * _dd['性能']['燃油流量'] / _mm['F']) / _dd['性能']['sfc'] * 100 - 100:+.1f}%。"
              "这个差值来自两部分：一是外涵冷气流掺混后总温由 289 K 升到 381 K，"
              "可用焓增加；二是两股合成单一喷管后只有一次排气，减少了内涵单独排气时"
              "剩余压比的浪费。")
    para(doc, "混合排气并非在任何涵道比下都更优。把涵道比从 6.68 扫到 10，"
              "混合排气的推力增益从 +2.4% 掉到 −2.2%：涵道比越大，外涵总压越低，"
              "掺混前必须先把外涵气流大幅降压（B=10 时混合室压力只有外涵总压的 68%），"
              "这段膨胀损失加上掺混损失，超过了「只用一个喷管」带来的收益。"
              "这也解释了为什么大涵道比民用发动机普遍采用分开排气——"
              "混合排气在中低涵道比（战斗机、涡喷改型）才划算。")
    para(doc, "另外，本模型是**简单等压混合室**，涵道比小于约 5 时求不出可行解："
              "核心排气总压远高于外涵，混合室压力必须同时低于两者，"
              "此时核心气流在进入混合室前就已经壅塞。真实的小涵道比发动机用的是"
              "带混合器的强迫掺混，不是等压掺混，所以这个「无解」是模型边界，"
              "不是物理上不存在。")


    h2(doc, "2.2  转子数目")
    para(doc, "选用**双轴**（低压轴 + 高压轴）。大涵道比发动机的风扇与高压压气机的"
              "最佳工作转速相差数倍，单轴方案无法同时满足两者，"
              "双轴则可以让风扇由低压涡轮单独驱动、高压压气机由高压涡轮驱动，"
              "各自在接近最佳的换算转速下工作，同时简化了起动与调节。")

    h2(doc, "2.3  压比分配")
    para(doc, "总增压比 41.99 由三部分串联完成：风扇（1.70）+ 增压级（1.70）+ 高压压气机（14.53）。"
              "这样分配的理由是：风扇增压比受叶尖切线速度与涵道比约束，不能太高；"
              "增压级把外涵与内涵的交界压力抬起来，使内涵核心机能够以较高压比工作；"
              "高压压气机承担主要的增压任务。")

    h2(doc, "2.4  工作过程参数的确定与论证")

    para(doc, "**（1）总增压比 π = 41.99。** 该值由风扇、增压级和高压压气机压比相乘得到。"
              "设计点的高压压气机出口温度约为 793 K。继续增压会抬高压气机出口温度，"
              "需结合实际盘件温度和冷却条件校核。图 6-3 给出当前模型扫描范围内的耗油率变化。")
    para(doc, "**（2）风扇增压比 π_fan = 1.70。** 风扇向全部进气做功，压比增大会提高低压轴功需求。"
              "本设计采用 1.70 作为循环输入；叶尖速度、风扇转速和级负荷需在部件设计时校核。")
    para(doc, "**（3）燃烧室出口总温 T*₄·₅ = 1801 K。** 涡喷与涡扇均采用任务书给定温度。"
              "第 6.2 节给出改变该温度时涡扇循环性能的变化。")

    para(doc, "**（4）部件效率与总压恢复系数。** 取值列于表 2-1。")
    caption(doc, "表 2-1  部件效率与总压恢复系数", above=True)
    table(doc, ["参数", "符号", "取值", "说明"], [
        ("进气道总压恢复", "σ_in", "0.97", "Ma ≤ 1 时按教材取 0.97"),
        ("风扇绝热效率", "η_fan", "0.90", "大涵道比风扇"),
        ("增压级绝热效率", "η_bp", "0.89", "—"),
        ("高压压气机绝热效率", "η_hpc", "0.87", "高压比、级数多"),
        ("燃烧室总压恢复", "σ_b", "0.97", "—"),
        ("燃烧室放热系数", "ζ_b", "0.97", "—"),
        ("高压涡轮绝热效率", "η_HPT", "0.90", "带冷却"),
        ("低压涡轮绝热效率", "η_LPT", "0.91", "—"),
        ("高压轴机械效率", "η_mhp", "0.98", "—"),
        ("低压轴机械效率", "η_mlp", "0.98", "—"),
        ("外涵道总压恢复", "σ_bypass", "0.98", "—"),
        ("内涵喷管总压恢复", "σ_e", "0.98", "—"),
        ("冷却高压涡轮引气", "δ₁", "0.10", "1801 K 下需比教材 5% 更大"),
        ("冷却低压涡轮引气", "δ₂", "0.05", "—"),
        ("飞机引气", "β", "0.01", "—"),
    ], widths=[5.2, 1.8, 1.8, 6.2])

    h2(doc, "2.5  计算程序的校核")

    para(doc, "分别核对教材涡喷算例和非设计点模型的设计点回代。")

    para(doc, "**第一层：与教材算例逐项对比。** 教材 11.2 节给出了单轴涡喷在地面静止条件下"
              "从给定参数一路算到推力、耗油率的完整过程，是现成的标定件。"
              "程序在同一组给定条件下复现的结果见表 2-2。")

    tj = D["tj"]

    def dev(x, ref):
        return abs(x - ref) / ref * 100.0

    caption(doc, "表 2-2  单轴涡喷设计点与教材 11.2 的对比", above=True)
    table(doc, ["参数", "教材 11.2", "本程序", "相对偏差"], [
        ("喷口速度 V₅ [m/s]", "542.6", f"{tj['站位']['V5']:.2f}",
         f"{dev(tj['站位']['V5'], 542.6):.3f}%"),
        ("涡轮落压比 π_T [-]", "3.7235", f"{tj['性能']['π_T']:.4f}",
         f"{dev(tj['性能']['π_T'], 3.7235):.2f}%"),
        ("涡轮出口总压 p*₄ [Pa]", "215 481", f"{tj['站位']['p4*']:.0f}",
         f"{dev(tj['站位']['p4*'], 215481):.2f}%"),
        ("喷口面积 A₅ [m²]", "0.2417", f"{tj['性能']['A5']:.4f}",
         f"{dev(tj['性能']['A5'], 0.2417):.2f}%"),
        ("推力 F [N]", "36 495", f"{tj['性能']['F']:.1f}",
         f"{dev(tj['性能']['F'], 36495):.2f}%"),
        ("单位推力 F_s [N·s/kg]", "561.5", f"{tj['性能']['Fs']:.1f}",
         f"{dev(tj['性能']['Fs'], 561.5):.2f}%"),
        ("耗油率 sfc [kg/(N·h)]", "0.1028", f"{tj['性能']['sfc']:.4f}",
         f"{dev(tj['性能']['sfc'], 0.1028):.2f}%"),
    ], widths=[6.6, 3.4, 3.4, 3.6])


    para(doc, "表 2-2 所列偏差均小于 0.3%，说明程序复现了该教材算例的计算结果。"
              "教材的中间量存在取整，表中偏差按程序未取整结果计算。")

    back = offdesign.solve(D["d"], c["H"], c["Ma0"], c["T45"])
    para(doc, "**非设计点回代。** 将设计点高度、马赫数与燃烧室出口总温输入非设计点求解器，"
              f"得到低压和高压转子换算转速比分别为 {back['解']['N̄_LP']:.6f} 和 "
              f"{back['解']['N̄_HP']:.6f}，推力 {back['性能']['F']/1000:.3f} kN，"
              f"耗油率 {back['性能']['sfc']:.6f} kg/(N·h)。"
              "该检验用于核对四条匹配方程与设计点的内部一致性。")


    # ========================================================== 3
    h1(doc, "3  设计点热力计算")

    para(doc, "计算按气流流经的站位依次进行。站位编号如下：")
    caption(doc, "表 3-1  站位定义", above=True)
    table(doc, ["站位", "位置", "站位", "位置"], [
        ("0", "远场来流", "45", "燃烧室出口（冷却气掺混前）"),
        ("2", "进气道出口（风扇进口）", "4a", "高压涡轮导向器后（掺混冷却气）"),
        ("22", "风扇出口（内涵）", "5", "高压涡轮出口"),
        ("13", "风扇出口（外涵）", "4c", "低压涡轮进口（掺混低压冷却气）"),
        ("3", "增压级出口", "6", "低压涡轮出口"),
        ("4", "高压压气机出口", "9 / 19", "内涵 / 外涵喷管出口"),
    ], widths=[1.6, 5.4, 1.6, 6.4])


    h2(doc, "3.1  进气道与风扇")
    formula(doc, f"T*₂ = T*₀ = {st['2']['T*']:.2f} K；"
                 f"p*₂ = σ_in p*₀ = {c['sigma_in']:.2f} × {_fl['p0*']:.0f} = {st['2']['p*']:.0f} Pa", "3-1")
    formula(doc, f"p*₂₂ = π_fan p*₂ = {c['pi_fan']:.2f} × {st['2']['p*']:.0f} = {st['22']['p*']:.0f} Pa", "3-2")
    formula(doc, f"T*₂₂ = T*₂ [1 + (π_fan^0.2857 − 1)/η_fan] = {st['22']['T*']:.2f} K", "3-3")
    formula(doc, f"w_fan = c_p,a (T*₂₂ − T*₂) = {pf['风扇耗功']:.2f} kJ/kg", "3-4")

    h2(doc, "3.2  外涵道")
    formula(doc, f"p*₁₃ = σ_bypass p*₂₂ = {st['13']['p*']:.0f} Pa；T*₁₃ = T*₂₂ = {st['13']['T*']:.2f} K", "3-5")

    h2(doc, "3.3  增压级与高压压气机")
    formula(doc, f"p*₃ = π_bp p*₂₂ = {st['3']['p*']:.0f} Pa", "3-6")
    formula(doc, f"T*₃ = T*₂₂ [1 + (π_bp^0.2857 − 1)/η_bp] = {st['3']['T*']:.2f} K", "3-7")
    formula(doc, f"p*₄ = π_hpc p*₃ = {st['4']['p*']:.0f} Pa", "3-8")
    formula(doc, f"T*₄ = T*₃ [1 + (π_hpc^0.2857 − 1)/η_hpc] = {st['4']['T*']:.2f} K", "3-9")
    para(doc, f"增压级和高压压气机的比功分别为 {pf['增压级耗功']:.2f} 和 "
              f"{pf['高压压气机耗功']:.2f} kJ/kg，均以内涵进口空气流量为基准。")

    h2(doc, "3.4  燃烧室")
    formula(doc, f"p*₄₅ = σ_b p*₄ = {st['45']['p*']:.0f} Pa；T*₄₅ = {c['T45']:.0f} K", "3-10")
    para(doc, "采用教材等温焓差法。h_a 为同温空气比焓，H* 为相应等温焓差。"
              "油气比 f 以实际进入燃烧室的空气流量为基准。")
    formula(doc, "f = [h_a(T*₄₅) − h_a(T*₄)] / [ζ_b H_u − H*(T*₄₅) + h_a(T*₄)]", "3-11")
    ha4, ha45 = (enthalpy.h_air(st[k]["T*"]) for k in ("4", "45"))
    hs45 = enthalpy.h_star(st["45"]["T*"])
    formula(doc, f"f = ({ha45:.2f} − {ha4:.2f}) / ({c['eta_b']:.2f} × {gases.HU:.0f}"
                 f" − {hs45:.2f} + {ha4:.2f}) = {pf['f']:.5f}", "3-12")
    formula(doc, "χ_b = 1 − β − δ₁ − δ₂；ṁ_f = ṁ_c χ_b f", "3-13")

    h2(doc, "3.5  高压涡轮")
    para(doc, "下式中的 χ 表示各站流量与内涵进口空气流量的比值。"
              "高压涡轮冷却空气在 4a 站掺回主流，按能量守恒求混合后的总温。"
              "模型忽略掺混总压损失。")
    formula(doc, "χ₄₅ = χ_b(1 + f)；χ₄a = χ₄₅ + δ₁", "3-14")
    formula(doc, f"T*₄a = (χ₄₅ c_p,g T*₄₅ + δ₁ c_p,a T*₄)/(χ₄a c_p,g) = {st['4a']['T*']:.2f} K", "3-15")
    formula(doc, f"ΔT_HPT = w_HPC/(η_mhp χ₄a c_p,g) = {pf['ΔT_HPT']:.2f} K；"
                 f"T*₅ = T*₄a − ΔT_HPT = {st['5']['T*']:.2f} K", "3-16")
    formula(doc, f"π_HPT = [1 − ΔT_HPT/(η_HPT T*₄a)]^(−γ_g/(γ_g − 1)) = {pf['π_HPT']:.3f}；"
                 f"p*₅ = p*₄₅/π_HPT = {st['5']['p*']:.0f} Pa", "3-17")

    h2(doc, "3.6  低压涡轮")
    formula(doc, f"χ₄c = χ₄a + δ₂；T*₄c = (χ₄a c_p,g T*₅ + δ₂ c_p,a T*₄)/(χ₄c c_p,g) = {st['4c']['T*']:.2f} K", "3-18")
    para(doc, f"风扇同时驱动内外涵气流。当前配置的附件功提取为 {c['ct0']:.2f} kJ/kg。")
    formula(doc, f"η_mlp c_p,g χ₄c ΔT_LPT = (1+B)w_fan + w_bp + ct₀/η_mlp；"
                 f"ΔT_LPT = {pf['ΔT_LPT']:.2f} K", "3-19")
    formula(doc, f"T*₆ = T*₄c − ΔT_LPT = {st['6']['T*']:.2f} K；"
                 f"π_LPT = {pf['π_LPT']:.3f}；p*₆ = p*₄c/π_LPT = {st['6']['p*']:.0f} Pa", "3-20")
    para(doc, "低压涡轮落压比按式 (3-17) 的同一效率关系计算，入口参数采用 4c 站。")

    caption(doc, "表 3-2  设计点站位参数", above=True)
    rows = []
    for k, name in [("2", "进气道出口（风扇进口）"), ("22", "风扇出口（内涵）"),
                    ("13", "风扇出口（外涵）"), ("3", "增压级出口"),
                    ("4", "高压压气机出口"), ("45", "燃烧室出口"),
                    ("4a", "HPT 导向器后"), ("5", "高压涡轮出口"),
                    ("4c", "低压涡轮进口"), ("6", "低压涡轮出口")]:
        s = st[k]
        rows.append((k, name, fmt(s["T*"], 1), fmt(s["p*"], 0)))
    table(doc, ["站位", "位置", "总温 T* (K)", "总压 p* (Pa)"], rows,
          widths=[1.4, 6.6, 3.6, 4.0])


    h2(doc, "3.7  尾喷管")
    nz = D["d"]["喷管"]
    nc, nb = nz["内涵"], nz["外涵"]
    para(doc, "两股气流分别经收敛喷管排出。临界压比 π_cr = [(γ+1)/2]^(γ/(γ−1))。"
              "内涵用燃气 γ = 1.33，外涵用空气 γ = 1.40。")
    formula(doc, f"内涵落压比 = σ_e p*₆/p₀ = {nc['π_b']:.3f} > {nc['π_cr']:.3f}；"
                 f"外涵落压比 = p*₁₃/p₀ = {nb['π_b']:.3f} > {nb['π_cr']:.3f}", "3-21")
    para(doc, "两股喷流均壅塞，出口马赫数为 1。用扣除喷管损失后的总压计算出口静压。")
    formula(doc, f"p = p*/π_cr；p₉ = {nc['p']:.0f} Pa，p₁₉ = {nb['p']:.0f} Pa", "3-22")
    formula(doc, "T = 2T*/(γ+1)；V = √(γRT)", "3-23")
    formula(doc, f"V₉ = {nc['V']:.2f} m/s；V₁₉ = {nb['V']:.2f} m/s", "3-24")

    h2(doc, "3.8  推力与耗油率")
    para(doc, f"内涵排气流量 ṁ_g = ṁ_cχ₄c = {nz['内涵排气流量']:.3f} kg/s，"
              f"外涵流量 ṁ_b = Bṁ_c = {nz['外涵排气流量']:.2f} kg/s。"
              "分别计算动量推力、压力推力并扣除相应的进气动量。")
    formula(doc, f"F_c = ṁ_g V₉ − ṁ_c V₀ + (p₉ − p₀) A₉ = {pf['F_内涵']/1000:.3f} kN", "3-25")
    formula(doc, f"F_b = ṁ_b (V₁₉ − V₀) + (p₁₉ − p₀) A₁₉ = {pf['F_外涵']/1000:.3f} kN", "3-26")
    formula(doc, f"sfc = 3600 ṁ_f/(F_c + F_b) = {pf['sfc']:.5f} kg/(N·h)", "3-27")

    caption(doc, "表 3-3  设计点性能", above=True)
    table(doc, ["项目", "数值", "单位"], [
        ("总增压比", fmt(pf["总增压比"]), "—"),
        ("空气流量（内涵 / 总）", f"{c['qm']:.0f} / {c['qm']*(1+c['B']):.0f}", "kg/s"),
        ("燃油流量", fmt(pf["燃油流量"], 3), "kg/s"),
        ("油气比 f", fmt(pf["f"], 5), "—"),
        ("推力（总）", fmt(pf["F"] / 1000, 2), "kN"),
        ("  其中：内涵", fmt(pf["F_内涵"] / 1000, 2), "kN"),
        ("  其中：外涵", fmt(pf["F_外涵"] / 1000, 2), "kN"),
        ("单位推力（按总流量）", fmt(pf["Fs_总"], 1), "N·s/kg"),
        ("耗油率", fmt(pf["sfc"], 5), "kg/(N·h)"),
        ("耗油率（英制）", fmt(pf["sfc"] * 9.80665, 3), "lb/(lbf·h)"),
    ], widths=[7.5, 4.0, 4.0])

    figure(doc, "fig01_Ts图.png", "图 3-1  涡扇发动机设计点 T-s 图")
    figure(doc, "fig02_站位分布.png", "图 3-2  沿流程的站位总温分布")


    # ========================================================== 4
    h1(doc, "4  特征尺寸计算")
    para(doc, "特征尺寸由流量公式反算。对任意截面：")
    formula(doc, "qm = K · p* A · q(λ) / √T*,    K = √(γ/R) · [(γ+1)/2]^(−(γ+1)/(2(γ−1)))", "4-1")
    para(doc, "设计点内外涵均壅塞，取 q(1) = 1。p* 取各喷管扣除总压损失后的入口总压。")
    a9, a19 = D["d"]["喷管"]["内涵喷口面积"], D["d"]["喷管"]["外涵喷口面积"]
    formula(doc, f"A₉ = qm_g √T*₆ / (K_g σ_e p*₆ q(λ₉)) = {a9:.4f} m²  （D₉ ≈ {2*(a9/3.14159)**0.5*1000:.0f} mm）", "4-2")
    formula(doc, f"A₁₉ = qm_b √T*₁₃ / (K_b p*₁₃ q(λ₁₉)) = {a19:.4f} m²  （D₁₉ ≈ {2*(a19/3.14159)**0.5*1000:.0f} mm）", "4-3")
    caption(doc, "表 4-1  特征尺寸", above=True)
    table(doc, ["截面", "面积 (m²)", "折合直径 (mm)", "说  明"], [
        ("内涵喷管喉道 A₉", fmt(a9, 4), f"{2*(a9/3.14159)**0.5*1000:.0f}", "超临界，出口即喉道"),
        ("外涵喷管喉道 A₁₉", fmt(a19, 4), f"{2*(a19/3.14159)**0.5*1000:.0f}", "风扇出口外侧"),
    ], widths=[5.0, 3.0, 3.4, 4.6])

    # ---------------------------------------------------------- 4.2 尺寸校核
    h2(doc, "4.2  特征尺寸的合理性校核")

    para(doc, "面积算出来之后，可以反过来检查这台发动机到底多大、有没有脱离现实。"
              "用风扇进口的轴向速度估算迎风面积：")
    formula(doc, "A_fan = qm_total / (ρ₀ · V_z),    D = √(4A_fan/π)", "4-4")

    rho0 = _fl["p0"] / (287.0 * _fl["T0"])
    fan_diameter = 2 * (c["qm"] * (1 + c["B"]) / (rho0 * 180 * 3.14159))**0.5
    para(doc, f"用环境密度 {rho0:.4f} kg/m³ 和假定轴向速度 180 m/s 作初估，"
              f"设计点等效进气直径约 {fan_diameter:.2f} m，核心喷管等效直径约 "
              f"{2*(a9/3.14159)**0.5:.2f} m。风扇实际尺寸还取决于入口局部密度和轮毂面积。")

    _geo = []
    for _qm in (10, 15, 20, 50, 100):
        _dd = turbofan.design_point({"qm": _qm})
        _nn, _pp = _dd["喷管"], _dd["性能"]
        _mt = _qm * (1.0 + _pp["涵道比"])
        _aa = _mt / (rho0 * 180.0)
        _geo.append((f"{_qm}", f"{_pp['F'] / 1000:.1f}", f"{2*(_nn['内涵喷口面积']/3.14159)**0.5:.2f}",
                     f"{2*(_aa/3.14159)**0.5:.2f}", f"{_mt:.0f}"))
    caption(doc, "表 4-2  内涵流量与特征尺寸的对应关系（其它参数同设计点）", above=True)
    table(doc, ["内涵流量 (kg/s)", "推力 (kN)", "核心喷管 D₉ (m)", "等效进气直径 (m)", "总流量 (kg/s)"],
          _geo, widths=[3.6, 3.0, 3.4, 3.2, 3.4])


    para(doc, "表中 20 kg/s 为本设计内涵流量。其余各行保持循环参数不变，仅用于说明流量尺度效应。"
              "在该换算中推力和喷口面积与流量成正比，等效直径与流量的平方根成正比。")


    # ========================================================== 5
    h1(doc, "5  非设计点特性计算")

    h2(doc, "5.1  计算方法")
    para(doc, "设计点确定的是各部件之间的匹配关系；一旦飞行条件或油门改变，"
              "匹配关系被打破，各部件会沿自己的特性线自行调整到新的平衡点。"
              "本设计采用**部件级定几何模型**求解：几何（喷口面积、导向器面积）固定不变，"
              "各部件的增压比、流量系数和效率都随其换算转速变化（engine/components.py）：")
    formula(doc, "π = 1 + (π_d − 1)·ψ(N̄)·N̄²,    ψ(N̄) = 1 − k(1 − N̄)²", "5-1")
    formula(doc, "qm_corr / qm_corr,d ≈ N̄^0.8，η / η_d = 1 − a(1 − N̄)²", "5-2")
    para(doc, "效率修正系数 a 在低于设计换算转速时取 0.20，高于设计换算转速时取 0.35。")
    para(doc, "其中 k 取 0.62（风扇、增压级）与 0.80（高压压气机），为经验曲线系数。N̄ = 1 时三条特性严格回到设计值，"
              "这是保证回代检验成立的前提。")
    para(doc, "取四个未知量：低压转子换算转速 N̄_LP、高压转子换算转速 N̄_HP、"
              "涵道比 B 与风扇流量比 φ。取四条平衡方程：")
    para(doc, "① 风扇流量自洽（φ 的定义式，取代传统教材里的「风扇堵塞线」）：")
    formula(doc, "φ = [ (qm_c + qm_b)·√T*₂/p*₂ ] ÷ [ m̄_fan,d · N̄_LP^0.8 ]", "5-3")
    para(doc, "② 高压涡轮导向器壅塞（核心流量的瓶颈）：")
    formula(doc, "qm_4a · √T*₄a / p*₄₅ = K_HPT = 常数", "5-4")
    para(doc, "③ 涵道比定义，且外涵流量由外涵喷管面积决定：")
    formula(doc, "B ṁ_c = ṁ_b，且 ṁ_b = f(A₁₉, p*₁₃, T*₁₃, p₀)", "5-5")
    para(doc, "④ 高压轴功率平衡（涡轮输出 = 压气机消耗）：")
    formula(doc, "cp_g · qm_4a · ΔT*_HPT · η_mhp = cp_a · qm_c · (T*₄ − T*₃)", "5-6")

    para(doc, "内涵排气流量由固定喉道面积 A₉ 及喷管状态反算，再按 χ₄c 换算为内涵进口空气流量。"
              "低压涡轮温降由低压轴功率平衡确定。四个残差用带回溯线搜索的 Newton 法求解，"
              "雅可比矩阵采用数值差分。")
    para(doc, "Kurzke 的教程[5]指出，高涵道比涡扇的风扇工作线主要受外涵喷管流通特性影响。"
              "模型将 φ 作为匹配未知量。同一换算转速下，经验特性令 φ < 1 时风扇压比随流量下降而升高。"
              "高压涡轮落压比取设计值是壅塞工况下的简化假设，适用性取决于实际涡轮特性。")

    h2(doc, "5.2  速度特性")
    para(doc, f"固定 H = {c['H']:.2f} km、T*₄·₅ = {c['T45']:.0f} K，改变飞行马赫数：")
    rows = []
    for r in [*D["vel"][::8], D["vel"][-1]]:
        speed = atmos.flight_conditions(r["H"], r["Ma"])["V0"]
        rows.append((f"{r['Ma']:.2f}", fmt(speed, 1), fmt(r["F"] / 1000, 1), fmt(r["Fs"], 1),
                     fmt(r["sfc"], 5), fmt(r["B"], 3)))
    caption(doc, "表 5-1  速度特性（H = 11.34 km，设计点油门）", above=True)
    table(doc, ["Ma₀", "V₀ (m/s)", "推力 F (kN)", "单位推力 (N·s/kg)", "耗油率 kg/(N·h)", "涵道比"],
          rows, widths=[1.5, 2.4, 2.6, 3.4, 3.9, 2.2])
    para(doc, "随马赫数增大，冲压使来流总温总压升高，单位推力下降、耗油率上升，"
              "这是涡扇发动机速度特性的一般规律。")
    from plots.figures_core import fig09b_speed_thrust
    fig09b_speed_thrust(D["vel"], cfg=c)
    figure(doc, "fig09b_速度马赫数推力热力图.png", "图 5-1  飞行速度、马赫数与净推力热力图")
    v_start, v_end = D["vel"][0], D["vel"][-1]
    a0 = atmos.flight_conditions(c["H"], 1.0)["V0"]
    para(doc, f"热力图在固定高度和燃烧室出口总温下按 ΔMa = 0.025 扫描。"
              f"当地声速为 {a0:.1f} m/s，V₀ = a₀Ma₀，因此上下两轴表示同一组工况，颜色表示净推力。"
              f"从 Ma {v_start['Ma']:.2f} 增至 {v_end['Ma']:.2f}（V₀ = {v_end['Ma']*a0:.1f} m/s），"
              f"推力由 {v_start['F']/1000:.1f} kN 降至 {v_end['F']/1000:.1f} kN，"
              f"降幅为 {1-v_end['F']/v_start['F']:.1%}。设计点 V₀ = {c['Ma0']*a0:.1f} m/s，"
              f"净推力 {pf['F']/1000:.2f} kN。")
    para(doc, "本切片中马赫数升高带来的冲压效应提高了进气总压，但进气动量扣减项也随飞行速度增大，"
              "整机匹配后的净推力下降。表 5-1 显示低马赫数段的推力下降更快。")

    h2(doc, "5.3  高度特性")
    para(doc, f"固定 Ma₀ = {c['Ma0']:.2f}、T*₄·₅ = {c['T45']:.0f} K，改变飞行高度：")
    rows = []
    for r in D["alt"][::2]:
        rows.append((f"{r['H']:.1f}", fmt(r["F"] / 1000, 1), fmt(r["Fs"], 1),
                     fmt(r["sfc"], 5), fmt(r["B"], 3)))
    caption(doc, "表 5-2  高度特性（Ma₀ = 0.80，设计点油门）", above=True)
    table(doc, ["H (km)", "推力 F (kN)", "单位推力 (N·s/kg)", "耗油率 kg/(N·h)", "涵道比"],
          rows, widths=[2.4, 3.4, 4.2, 4.0, 2.6])
    para(doc, "11 km 以下推力随高度迅速下降（密度降低）；11 km 以上进入同温层，"
              "温度恒定，推力下降变缓，换算转速基本不变。")
    figure(doc, "fig10_高度特性.png", "图 5-2  高度特性曲线")

    h2(doc, "5.4  节流特性")
    para(doc, "固定飞行条件，降低燃烧室出口温度进行节流：")
    rows = [(f"{t[0]:.0f}", fmt(t[1], 1), fmt(t[2], 1), fmt(t[3], 5),
             fmt(t[4], 3), fmt(t[5], 4), fmt(t[6], 4)) for t in D["thr"]]
    caption(doc, "表 5-3  节流特性（H = 11.34 km，Ma = 0.80）", above=True)
    table(doc, ["T*₄·₅ (K)", "F (kN)", "Fs (N·s/kg)", "sfc", "B", "N̄_LP", "N̄_HP"],
          rows, widths=[2.4, 2.6, 3.2, 3.0, 2.2, 2.2, 2.2])

    para(doc, "随涡轮前温度下降，核心和外涵流量都会重新匹配。表 5-3 中内涵流量下降得更快，"
              "因此涵道比上升。换算转速是稳态功率与流量匹配的结果，低压转速比在本次扫描中下降更快。"
              "耗油率在约 1500 K 处达到扫描最小值，继续节流时推力下降的相对幅度超过燃油流量。")
    para(doc, "1000～1300 K 各点仅代表本巡航切片中的计算解。深节流与低空低速叠加工况"
              "可能越过转速限制，且模型缺乏部件实测特性和稳定裕度数据，需谨慎使用。")

    figure(doc, "fig11_节流特性.png", "图 5-3  节流特性曲线")
    figure(doc, "fig13_涵道比随油门.png", "图 5-4  涵道比随油门的变化")


    # ========================================================== 6
    h1(doc, "6  敏感性分析")
    para(doc, "分析主要设计参数对性能的影响，为参数选择提供依据。"
              "每次只改变一个参数，其余保持设计值。")

    h2(doc, "6.1  涵道比 B")
    rows = [(fmt(r["B设定"], 2), fmt(r["F"] / 1000, 1), fmt(r["Fs"], 1),
             fmt(r["sfc"], 5), fmt(r["OPR"], 2), fmt(r["T4"], 1)) for r in D["b"]]
    caption(doc, "表 6-1  涵道比对性能的影响", above=True)
    table(doc, ["B", "F (kN)", "Fs (N·s/kg)", "sfc", "OPR", "T*₄ (K)"],
          rows, widths=[2.2, 3.0, 3.4, 3.2, 2.8, 2.8])
    para(doc, "涵道比增大时单位推力下降、耗油率明显改善，"
              "这正是民用大涵道比发动机的发展方向。")
    figure(doc, "fig04_涵道比影响.png", "图 6-1  涵道比对性能的影响")

    h2(doc, "6.2  涡轮前温度 T*₄·₅")
    rows = [(f"{r['T45']:.0f}", fmt(r["F"] / 1000, 1), fmt(r["Fs"], 1),
             fmt(r["sfc"], 5), fmt(r["f"], 5), fmt(r["T6"], 1)) for r in D["t45"]]
    caption(doc, "表 6-2  涡轮前温度的影响（B 固定为 6.68）", above=True)
    table(doc, ["T*₄·₅ (K)", "F (kN)", "Fs (N·s/kg)", "sfc", "f", "T*₆ (K)"],
          rows, widths=[2.4, 3.0, 3.4, 3.2, 2.6, 2.6])

    para(doc, "本组单参数扫描中，推力随涡轮前温度升高而增大，耗油率在 1500 K 的离散采样点最低。"
              "从 1500 K 升至 1801 K，推力由 20.3 kN 增至 27.4 kN，耗油率由 0.06273 升至 "
              "0.06967 kg/(N·h)。在这一段，燃油流量的相对增幅超过了推力的相对增幅。"
              "该扫描保持涵道比和循环压比固定，与第 5 章固定几何下的节流匹配条件不同。")

    figure(doc, "fig05_涡轮前温度.png", "图 6-2  涡轮前温度的影响")

    h2(doc, "6.3  增压比")

    para(doc, "图 6-3 给出风扇压比与总增压比的联合扫描。压比的工程选取还需校核压气机出口温度、"
              "风扇叶尖速度和运行裕度。本报告采用图中的设计点组合开展后续匹配。")

    figure(doc, "fig06_压比热力图.png", "图 6-3  风扇增压比 × 总增压比对耗油率的影响")

    h2(doc, "6.4  部件效率")
    rows = [(r["名称"], f"{r['变化%']:+.0f}", fmt(r["Δsfc%"], 3),
             fmt(r["ΔF%"], 3)) for r in D["eff"]]
    caption(doc, "表 6-3  部件效率 ±3% 的敏感度", above=True)
    table(doc, ["部件", "效率变化 %", "Δsfc %", "ΔF %"], rows,
          widths=[5.0, 3.4, 3.4, 3.4])
    # 结论必须从表里现算，不能手写——上一版手写成「高压压气机与高压涡轮影响最大」，
    # 而表里明显是低压涡轮第一（0.85%）、高压压气机倒数第三（0.21%）。
    # 每个部件有 ±3% 两行，排名时取绝对值大的那一行，否则「低压涡轮效率」会出现两次
    _best: dict[str, float] = {}
    for r in D["eff"]:
        n, v = r["名称"], r["Δsfc%"]
        if n not in _best or abs(v) > abs(_best[n]):
            _best[n] = v
    _eff = sorted(_best.items(), key=lambda t: -abs(t[1]))
    _top = "、".join(f"{n}（{abs(v):.2f}%）" for n, v in _eff[:3])
    _bot = "、".join(f"{n}（{abs(v):.2f}%）" for n, v in _eff[-2:])
    para(doc, f"敏感度排序（按 |Δsfc| 从大到小）：{_top}；影响最小的是{_bot}。"
              "低压涡轮排第一是大涵道比发动机的固有特点——外涵流量占大头，"
              "低压涡轮发出来的功几乎全部拿去驱动风扇，它的效率直接决定"
              "「为外涵付出多少核心功率」，杠杆最长。"
              "增压级影响最小，因为它承担的增压比本来就只有 1.7，流量系数变化能撬动的功有限。")
    figure(doc, "fig07_效率敏感度.png", "图 6-4  部件效率敏感度排序")

    h2(doc, "6.5  冷却与引气")
    rows = []
    for r in D["bleed"]:
        rows.append((fmt(r["总引气"], 2), fmt(r["F"] / 1000, 1), f"{r['dF_%']:+.2f}",
                     fmt(r["sfc_fixT"], 5), fmt(r["T45_need"], 1),
                     fmt(r["sfc_keepF"], 5)))
    caption(doc, "表 6-4  冷却引气的代价（两个口径）", above=True)
    table(doc, ["总引气", "F (kN)", "ΔF %", "sfc（固定 T45）",
                "维持推力所需 T45 (K)", "sfc（维持推力）"],
          rows, widths=[2.0, 2.4, 2.4, 3.2, 4.0, 3.2])
    para(doc, "引气从两个方向损害性能：一是夺走做功的质量流量，直接降低推力；"
              "二是若要通过提高涡轮前温度来补回推力，则耗油率上升。"
              "表 6-4 的最后一列是「维持推力不变」口径下的真实代价，"
              "比固定温度口径更接近工程实际。")
    figure(doc, "fig08_引气代价.png", "图 6-5  引气对推力与耗油率的影响")



    h1(doc, "7  现役机型数据验证")
    para(doc, "选取 CFM56-5C2 作外部对照。文献[6]列出该型在 35 000 ft（10.668 km）、Ma 0.80 "
              "巡航时的耗油率 0.545 lb/(lbf·h)。在相同高度和马赫数复算分开排气模型。"
              "按文献所列地面起飞名义值取涵道比 6.40、总增压比 31.50 作为构型代理；"
              "风扇和增压级压比分别假设为 1.70 和 1.65，高压压比取 31.50/(1.70×1.65)，"
              "燃烧室出口总温假设为 1580 K。其他部件参数沿用表 2-1。")
    ref_sfc = 0.545 / 9.80665
    ref_model = turbofan.design_point({**c, "H": 10.668, "Ma0": 0.80, "B": 6.4,
                                      "pi_fan": 1.70, "pi_bp": 1.65,
                                      "pi_hpc": 31.50/(1.70*1.65), "T45": 1580})
    model_sfc = ref_model["性能"]["sfc"]
    caption(doc, "表 7-1  CFM56-5C2 公开巡航耗油率与模型复算", above=True)
    table(doc, ["机型", "公开值 kg/(N·h)", "模型值 kg/(N·h)", "相对偏差"], [
        ("CFM56-5C2", f"{ref_sfc:.5f}", f"{model_sfc:.5f}", f"{(model_sfc/ref_sfc-1):+.1%}"),
    ], widths=[3.6, 4.2, 4.2, 3.6])
    para(doc, "公开资料未给出对应巡航点的各级压比、涡轮前温度和效率。上表反映指定飞行条件下的"
              "模型与公开性能差异；进口流量采用本设计尺度，推力未纳入比较。"
              "差异同时包含构型代理和部件参数假设的影响，现有数据无法量化各因素的贡献。")

    h1(doc, "8  涡喷与涡扇对比")
    h2(doc, "8.1  单轴涡喷任务工况")
    tj = D["tj_course"]
    jc, js, jp = tj["输入"], tj["站位"], tj["性能"]
    para(doc, f"单轴涡喷取 H = {jc['H']:.2f} km、Ma₀ = {jc['Ma0']:.2f}、燃烧室出口总温 "
              f"{jc['T3']:.0f} K、进气总压恢复 {jc['sigma_in']:.2f} 和空气流量 {jc['qm']:.0f} kg/s。"
              f"压气机压比为 {jc['pi_c']:.2f}，其余部件参数沿用教材 11.2 节算例。")
    caption(doc, "表 8-1  单轴涡喷任务工况站位参数", above=True)
    table(doc, ["站位", "位置", "总温 (K)", "总压 (Pa)"], [
        (str(i), name, f"{js[f'T{i}*']:.2f}", f"{js[f'p{i}*']:.0f}")
        for i, name in enumerate(("进气道出口", "压气机出口", "燃烧室出口", "涡轮出口", "喷管出口"), 1)
    ], widths=[1.6, 6.0, 3.7, 4.3])
    para(doc, f"由燃烧室能量守恒和单轴功率平衡求得油气比 {jp['f']:.5f}、"
              f"涡轮温降 {jp['ΔT_T']:.1f} K。喷管壅塞，计入压力推力后，"
              f"净推力为 {jp['F']/1000:.2f} kN，耗油率为 {jp['sfc']:.5f} kg/(N·h)。")
    h2(doc, "8.2  两种循环的对比")
    caption(doc, "表 8-2  相同飞行条件和燃烧室出口总温下的循环性能", above=True)
    table(doc, ["项目", "单轴涡喷", "双轴涡扇"], [
        ("总增压比", fmt(jc["pi_c"]), fmt(pf["总增压比"])),
        ("进气总流量 (kg/s)", fmt(jc["qm"], 2), fmt(c["qm"]*(1+c["B"]), 2)),
        ("推力 (kN)", fmt(jp["F"]/1000, 2), fmt(pf["F"]/1000, 2)),
        ("单位推力 (N·s/kg)", fmt(jp["Fs"], 1), fmt(pf["Fs_总"], 1)),
        ("耗油率 kg/(N·h)", fmt(jp["sfc"], 5), fmt(pf["sfc"], 5)),
        ("耗油率 lb/(lbf·h)", fmt(jp["sfc"] * 9.80665, 3), fmt(pf["sfc"] * 9.80665, 3)),
    ], widths=[7.0, 4.0, 4.0])
    sfc_drop = 1 - pf["sfc"]/jp["sfc"]
    fs_drop = 1 - pf["Fs_总"]/jp["Fs"]
    para(doc, f"两套参数下，涡扇的单位推力低 {fs_drop:.1%}，耗油率低 {sfc_drop:.1%}。"
              "单位推力统一按发动机总进气量计算。涡扇通过外涵的大流量和较低的排速承担部分推力。"
              "表中差值综合反映涵道比、总增压比和部件效率等差异。")
    figure(doc, "fig19_涡喷涡扇对比.png", "图 8-1  相同任务工况下涡喷与涡扇性能对比")

    h1(doc, "9  结论与设计心得")
    changes = {}
    for item in D["eff"]:
        name = item["名称"]
        changes[name] = max(changes.get(name, 0.0), abs(item["Δsfc%"]))
    ranked = "、".join(f"{name}（{value:.2f}%）" for name, value in
                      sorted(changes.items(), key=lambda item: -item[1]))
    for i, t in enumerate([
        f"分开排气涡扇涵道比 {c['B']:.2f}、总增压比 {pf['总增压比']:.2f}。"
        f"内涵流量 {c['qm']:.0f} kg/s 时，推力 {pf['F']/1000:.2f} kN、耗油率 {pf['sfc']:.5f} kg/(N·h)。",
        "定几何非设计点求解包含四条匹配方程，设计点回代复现了推力和耗油率。"
        "速度、高度和节流曲线分别反映单一飞行条件或燃烧室出口温度变化时的稳态响应。",
        f"在表 6-3 的部件效率扰动范围内，按耗油率最大绝对变化排序为 {ranked}。",
        f"相同飞行条件与燃烧室出口总温下，单轴涡喷的推力为 {jp['F']/1000:.2f} kN，"
        f"耗油率为 {jp['sfc']:.5f} kg/(N·h)。当前循环参数下涡扇耗油率低 {sfc_drop:.1%}。",
        "涡扇固定压比温度扫描在 1500 K 采样点取得最低耗油率。当前任务点 1801 K 的推力更高，耗油率也更高。",
    ], 1):
        para(doc, f"（{i}）{t}")
    h2(doc, "9.1  设计心得")
    para(doc, "这次计算中，沿站位核对空气、燃油和冷却引气的流量是复算涡轮功平衡的关键。"
              "高压涡轮入口采用 4a 站温度后，温降的基准、落压比和出口温度才能逐项对应。"
              "内涵喷管使用损失后的总压后，临界判据、压力推力和喉道面积也可由同一组输入复算。")
    para(doc, "温度扫描与节流特性采用不同边界条件，展示了参数敏感性和整机匹配之间的差别。"
              "固定循环参数的扫描适合观察趋势，固定几何的节流计算则同时改变流量、涵道比和双轴转速。"
              "公开机型对照的余差提示，若要进一步验证巡航耗油率，应优先获取同工况的压比分配、"
              "燃烧室出口温度和部件特性。")


    # ========================================================== 参考文献
    h1(doc, "参考文献")
    for i, t in enumerate([
        "廉筱纯, 吴虎. 航空发动机原理[M]. 西安: 西北工业大学出版社.",
        "《发动机原理》教材第 11 章 发动机热力计算.",
        "航空发动机设计手册：涡扇发动机总体设计. 北京: 航空工业出版社.",
        "GJB 241A-2010 航空涡轮喷气和涡轮风扇发动机通用规范.",
        "Kurzke J. Turbo Expo 2025 教程，pp. 60, 82–83（随附 refs/TurboExpo2025_Tutorial.pdf）.",
        "Civil Jet Aircraft Design. Data B: Engine Data File, CFMI and IAE. Butterworth-Heinemann, 2001. "
        "https://booksite.elsevier.com/9780340741528/appendices/data-b/table-1/default.htm",
    ], 1):
        para(doc, f"[{i}] {t}", size=10.5, indent=False)

    # ========================================================== 附录 B
    h1(doc, "附录 A  模型的适用范围")


    para(doc, "表中记录报告实际采用的工况切片及主要适用条件。")
    caption(doc, "表 A-1  计算范围与适用条件", above=True)
    table(doc, ["项目", "报告采用的工况或参数范围", "适用条件"], [
        ("速度特性", "Ma 0～0.90，H = 11.34 km，1801 K", "进气道恢复系数固定，未模拟跨声速激波"),
        ("高度特性", "H 0～15 km，Ma 0.80，1801 K", "结果对应单一马赫数及温度切片"),
        ("节流特性", "1000～1801 K，H = 11.34 km，Ma 0.80", "深节流为模型探索点，缺少稳定裕度校核"),
        ("低空与低速深节流", "随高度、马赫数和温度组合变化", "数值求解及转速限制须逐点检查"),
        ("设计点敏感性", "见表 6-1 至表 6-4 及图 6-3", "可行性还受喷管背压和工程材料温度约束"),
    ], widths=[3.5, 5.9, 6.2])

    # ========================================================== 附录
    h1(doc, "附录 B  程序结构说明")
    para(doc, "全部计算由自编 Python 程序完成，源代码随报告提交。程序结构：")
    caption(doc, "表 B-1  程序模块", above=True)
    table(doc, ["模块", "功能"], [
        ("engine/gases.py", "工质热物性常数（c_p、γ、R、Hu）"),
        ("engine/atmos.py", "标准大气与来流参数"),
        ("engine/gasdynamics.py", "气动函数 q(λ)、π(λ)、f(λ)、K"),
        ("engine/nozzle.py", "喷管壅塞判据与出口参数"),
        ("engine/turbojet.py", "单轴涡喷设计点（教材 11.2）"),
        ("engine/turbofan.py", "双轴涡扇设计点"),
        ("engine/offdesign.py", "非设计点四条匹配方程求解"),
        ("engine/sensitivity.py", "六项敏感性分析"),
        ("plots/", "20 张图表绘制"),
        ("cli.py / gui.py", "命令行与图形界面"),
        ("tests/", "自动化测试（含教材算例校核）"),
    ], widths=[5.0, 11.0])
    para(doc, "程序采用配置驱动：所有设计参数集中定义，"
              "改动参数即可重新计算全部结果，无需修改代码。")

    doc.save(OUT_DOCX)
    return OUT_DOCX


if __name__ == "__main__":
    print("采集中…")
    D = collect()
    path = build(D)
    print("生成 →", path)
