# -*- coding: utf-8 -*-
"""发动机热力计算面板（tkinter）—— 双轴涡扇 / 单轴涡喷 两个独立页签

结构（v1.1 改版）::

    标题条
    ├─ 页签「双轴涡扇」  大涵道比双轴涡扇设计点（分开排气 / 混合排气）
    │    左：排气方式 · 参数 · 高级参数（折叠）· 操作按钮
    │    右：4 张结果卡（推力 / 耗油率 / 涵道比 / 总压比）· 站位表 · 性能明细 · 提示
    └─ 页签「单轴涡喷」  教材 11.2 单轴涡喷设计点（golden case）
         左：教材 11.2 全部输入参数 · 操作按钮
         右：4 张结果卡 · 教材答案对照 · 站位表 · 性能明细

两套站位编号不同（涡扇 0-2-3-4…，涡喷 1-2-3-4-5），互不混用。

启动::

    python gui.py
    python gui.py --shot out/gui.png --tab turbojet   # 无人值守截图
    python gui.py --selftest                         # 自检，写 out/selftest.log
"""

import argparse
import csv
import json
import math
import os
import threading
import traceback

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

from engine import offdesign, turbofan, turbojet

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")

APP_TITLE = "发动机原理课程设计 · 热力计算面板"
APP_VERSION = "1.1.0"

BG = "#eef1f6"
CARD_BG = "#ffffff"
BORDER = "#d8dee9"
TEXT = "#1f2937"
MUTED = "#64748b"
ACCENT = "#1565c0"
HEADER_BG = "#153655"
DANGER = "#c62828"

FONT_UI = "Microsoft YaHei UI"

# 参数表：(键, 显示名, 单位)。分组顺序就是界面上的顺序。
FIELDS = [
    ("飞行条件", [
        ("H", "高度", "km"),
        ("Ma0", "马赫数", "-"),
        ("qm", "内涵流量", "kg/s"),
    ]),
    ("循环参数", [
        ("B", "涵道比", "-"),
        ("T45", "T45* 总温", "K"),
        ("pi_fan", "风扇增压比", "-"),
        ("pi_bp", "增压级压比", "-"),
        ("pi_hpc", "HPC 增压比", "-"),
    ]),
    ("部件效率", [
        ("eta_fan", "风扇", "-"),
        ("eta_bp", "增压级", "-"),
        ("eta_hpc", "高压压气机", "-"),
        ("eta_HPT", "高压涡轮", "-"),
        ("eta_LPT", "低压涡轮", "-"),
    ]),
    ("冷却与引气", [
        ("delta1", "冷却 HPT", "-"),
        ("delta2", "冷却 LPT", "-"),
    ]),
]

# 默认折叠：总压恢复、机械效率、飞机引气等平时不动的参数
FIELDS_ADVANCED = [
    ("总压恢复系数", [
        ("sigma_in", "进气道", "-"),
        ("sigma_b", "燃烧室", "-"),
        ("sigma_bypass", "外涵道", "-"),
        ("sigma_e_core", "内涵尾喷管", "-"),
        ("sigma_e_bypass", "外涵尾喷管", "-"),
    ]),
    ("其他效率与引气", [
        ("eta_b", "燃烧室效率", "-"),
        ("eta_mhp", "高压轴机械效率", "-"),
        ("eta_mlp", "低压轴机械效率", "-"),
        ("beta_bleed", "飞机引气", "-"),
        ("ct0", "功率提取系数", "kJ/kg"),
    ]),
]

# 单轴涡喷（教材 11.2）的输入参数
TURBOJET_FIELDS = [
    ("飞行条件", [
        ("H", "高度", "km"),
        ("Ma0", "马赫数", "-"),
        ("qm", "空气流量", "kg/s"),
    ]),
    ("循环参数", [
        ("pi_c", "压气机增压比", "-"),
        ("T3", "涡轮前总温", "K"),
    ]),
    ("总压恢复与效率", [
        ("sigma_in", "进气道恢复", "-"),
        ("eta_c", "压气机效率", "-"),
        ("sigma_b", "燃烧室恢复", "-"),
        ("zeta_b", "放热系数", "-"),
        ("eta_T", "涡轮效率", "-"),
        ("sigma_e", "喷管恢复", "-"),
    ]),
    ("冷却与机械", [
        ("v_col", "冷却空气系数", "-"),
        ("eta_m", "机械效率", "-"),
    ]),
]

TF_TIPS = {
    "H": "飞行高度（km）。>11 km 走同温层公式。",
    "Ma0": "飞行马赫数。0.80 为巡航状态。",
    "qm": "内涵空气流量 kg/s。外涵流量 = B × qm。",
    "B": "涵道比 = 外涵流量 / 内涵流量。任务书公式 B = 4 + 0.04N。",
    "T45": "燃烧室出口（高压涡轮进口）总温 K。任务书公式 T45 = 1600 + 3N。",
    "pi_fan": "风扇增压比。",
    "pi_bp": "增压级增压比（低压压气机）。",
    "pi_hpc": "高压压气机增压比。总增压比 = 三者乘积。",
    "eta_fan": "风扇等熵效率。",
    "eta_bp": "增压级等熵效率。",
    "eta_hpc": "高压压气机等熵效率。",
    "eta_HPT": "高压涡轮等熵效率。",
    "eta_LPT": "低压涡轮等熵效率。",
    "delta1": "冷却高压涡轮的引气比例（占总空气流量）。",
    "delta2": "冷却低压涡轮的引气比例。",
    "sigma_in": "进气道总压恢复系数。",
    "sigma_b": "燃烧室总压恢复系数。",
    "sigma_bypass": "外涵道总压恢复系数。",
    "sigma_e_core": "内涵尾喷管总压恢复系数。",
    "sigma_e_bypass": "外涵尾喷管总压恢复系数。",
    "eta_b": "燃烧室效率。",
    "eta_mhp": "高压轴机械效率。",
    "eta_mlp": "低压轴机械效率。",
    "beta_bleed": "飞机引气比例。",
    "ct0": "相对功率提取系数（kJ/kg）。",
}

TJ_TIPS = {
    "H": "飞行高度（km）。教材 11.2 golden case 取 0（地面静止）。",
    "Ma0": "飞行马赫数。教材 11.2 取 0。",
    "qm": "进入发动机的空气流量 kg/s。教材 11.2 取 65。",
    "pi_c": "压气机总增压比。教材 11.2 取 8.75。",
    "T3": "燃烧室出口（涡轮进口）总温 K。注意涡喷编号里 T3* 是涡轮前温度。",
    "sigma_in": "进气道总压恢复系数。",
    "eta_c": "压气机等熵效率。",
    "sigma_b": "燃烧室总压恢复系数。",
    "zeta_b": "燃烧室放热系数（完全燃烧程度）。",
    "eta_T": "涡轮等熵效率。",
    "sigma_e": "尾喷管总压恢复系数。",
    "v_col": "冷却空气占总流量的比例（引气不产生推力）。",
    "eta_m": "机械效率：涡轮功传给压气机的份额。",
}

# 涡喷站位（教材 11.2 的 1-2-3-4-5 编号，和涡扇那套不同）
TJ_STATIONS = [
    ("1", "进气道出口 / 压气机进口", "T1*", "p1*"),
    ("2", "压气机出口 / 燃烧室进口", "T2*", "p2*"),
    ("3", "燃烧室出口 / 涡轮进口", "T3*", "p3*"),
    ("4", "涡轮出口 / 喷管进口", "T4*", "p4*"),
    ("5", "喷管出口", "T5*", "p5*"),
]

# 教材 11.2 的答案（用于对照栏）
BOOK_ITEMS = [
    ("推力 F", "N", 36495.0, lambda p, st: p["F"], 0),
    ("单位推力 Fs", "N·s/kg", 561.5, lambda p, st: p["Fs"], 1),
    ("耗油率 sfc", "kg/(N·h)", 0.1028, lambda p, st: p["sfc"], 4),
    ("喷口速度 V5", "m/s", 542.6, lambda p, st: st["V5"], 1),
    ("喷口面积 A5", "m²", 0.2417, lambda p, st: p["A5"], 4),
]


# --------------------------------------------------------------------------
# 小工具
# --------------------------------------------------------------------------

class Tooltip:
    """悬停提示：在控件下方弹一个小窗，移开即销毁。"""

    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, _event=None):
        if self.tip is not None:
            return
        x = self.widget.winfo_rootx() + 16
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tip = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry("+%d+%d" % (x, y))
        tk.Label(tw, text=self.text, justify="left", bg="#1f2937", fg="white",
                 padx=8, pady=4, wraplength=340,
                 font=(FONT_UI, 9)).pack()

    def _leave(self, _event=None):
        if self.tip is not None:
            try:
                self.tip.destroy()
            except tk.TclError:
                pass
            self.tip = None


class ScrollFrame(tk.Frame):
    """左栏的可滚动容器（参数多、窗口小的时候不会顶掉底部按钮）"""

    def __init__(self, master, width=360):
        super().__init__(master, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, width=width, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")
        self.inner = tk.Frame(self.canvas, bg=BG)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)

    def _on_inner(self, _e=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas(self, e):
        self.canvas.itemconfigure(self._win, width=e.width)

    def contains(self, x_root, y_root):
        if not self.canvas.winfo_ismapped():
            return False
        x0, y0 = self.canvas.winfo_rootx(), self.canvas.winfo_rooty()
        return (x0 <= x_root < x0 + self.canvas.winfo_width()
                and y0 <= y_root < y0 + self.canvas.winfo_height())

    def scroll(self, delta):
        top, bottom = self.canvas.yview()
        if top <= 0.0 and bottom >= 1.0:
            return
        self.canvas.yview_scroll(int(-delta / 120), "units")

    def refresh(self):
        self.inner.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))


class Section(tk.Frame):
    """白底分组卡片：标题 + 内容区"""

    def __init__(self, master, title):
        super().__init__(master, bg=CARD_BG, highlightbackground=BORDER,
                         highlightthickness=1)
        tk.Label(self, text=title, bg=CARD_BG, fg=TEXT, anchor="w",
                 font=(FONT_UI, 10, "bold")).pack(fill="x", padx=10, pady=(7, 1))
        self.body = tk.Frame(self, bg=CARD_BG)
        self.body.pack(fill="x", padx=10, pady=(0, 8))


class StatCard(tk.Frame):
    """顶部大数字卡片"""

    def __init__(self, master, title, unit):
        super().__init__(master, bg=CARD_BG, highlightbackground=BORDER,
                         highlightthickness=1)
        tk.Label(self, text=title, bg=CARD_BG, fg=MUTED,
                 font=(FONT_UI, 9)).pack(anchor="w", padx=12, pady=(7, 0))
        self.value = tk.Label(self, text="—", bg=CARD_BG, fg=ACCENT,
                              font=("Segoe UI", 24, "bold"))
        self.value.pack(anchor="w", padx=12)
        tk.Label(self, text=unit, bg=CARD_BG, fg="#94a3b8",
                 font=(FONT_UI, 8)).pack(anchor="w", padx=12, pady=(0, 6))

    def set(self, text):
        self.value.config(text=text)


def _setup_style(root):
    """全局字体与 ttk 样式（clam 主题打底，统一配色）"""
    global FONT_UI
    try:
        families = set(tkfont.families(root))
    except Exception:
        families = set()
    for cand in ("Microsoft YaHei UI", "Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC"):
        if cand in families:
            FONT_UI = cand
            break
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(name).configure(family=FONT_UI, size=10)
        except Exception:
            pass

    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure(".", background=BG, foreground=TEXT, font=(FONT_UI, 10))
    st.configure("TFrame", background=BG)
    st.configure("TLabel", background=BG, foreground=TEXT)
    st.configure("TNotebook", background=BG, borderwidth=0)
    st.configure("TNotebook.Tab", padding=(18, 6), background="#dbe3ee",
                 foreground="#334155", font=(FONT_UI, 10))
    st.map("TNotebook.Tab", background=[("selected", CARD_BG)],
           foreground=[("selected", ACCENT)])
    st.configure("TButton", padding=(10, 4), font=(FONT_UI, 10))
    st.configure("Accent.TButton", background=ACCENT, foreground="#ffffff",
                 font=(FONT_UI, 10, "bold"))
    st.map("Accent.TButton",
           background=[("active", "#0d47a1"), ("pressed", "#0d47a1")],
           foreground=[("disabled", "#dbe3ee")])
    st.configure("TEntry", padding=(4, 3), fieldbackground="#ffffff")
    st.configure("Bad.TEntry", fieldbackground="#fde8e8")
    st.configure("Treeview", rowheight=23, font=(FONT_UI, 9), background=CARD_BG,
                 fieldbackground=CARD_BG, bordercolor=BORDER, borderwidth=1)
    st.configure("Treeview.Heading", font=(FONT_UI, 9, "bold"),
                 background="#e3e9f3", relief="flat")
    st.map("Treeview", background=[("selected", "#cfe2ff")],
           foreground=[("selected", TEXT)])
    st.configure("TRadiobutton", background=CARD_BG)
    st.configure("TCheckbutton", background=CARD_BG)
    st.configure("Vertical.TScrollbar", background="#cbd5e1")


def _value_str(v):
    """把默认值转成 Entry 里的文本（0.80 → '0.8'，不用科学计数）"""
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        return ("%.10g" % v)
    return str(v)


def _fmt_value(v):
    """性能明细里的一个人类可读格式。"""
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, (int, float)):
        if v != v:
            return "nan"
        av = abs(v)
        if av == 0:
            return "0"
        if av >= 1e5:
            return "{:,.0f}".format(v)
        if av >= 1000:
            return "{:,.1f}".format(v)
        if av >= 1:
            return ("%.4f" % v).rstrip("0").rstrip(".")
        return ("%.5g" % v)
    return str(v)


def _add_field_section(parent, group_title, items, defaults, variables, entries,
                       labels, tips=None):
    """建一个分组的所有「标签 + 输入框 + 单位」行。"""
    sec = Section(parent, group_title)
    sec.pack(fill="x", pady=(0, 6))
    body = sec.body
    body.grid_columnconfigure(0, weight=1)
    tips = tips or {}
    for i, (key, text, unit) in enumerate(items):
        lab = tk.Label(body, text=text, bg=CARD_BG, fg=TEXT, anchor="w",
                       font=(FONT_UI, 9))
        lab.grid(row=i, column=0, sticky="w", pady=2)
        var = tk.StringVar(value=_value_str(defaults.get(key, 0)))
        e = ttk.Entry(body, textvariable=var, width=11, justify="right")
        e.grid(row=i, column=1, padx=(8, 4), pady=1, sticky="e")
        tk.Label(body, text=unit, bg=CARD_BG, fg=MUTED, anchor="w", width=5,
                 font=(FONT_UI, 9)).grid(row=i, column=2, sticky="w")
        variables[key] = var
        entries[key] = e
        labels[key] = text
        if key in tips:
            Tooltip(lab, tips[key])
            Tooltip(e, tips[key])
    return sec


# --------------------------------------------------------------------------
# 页签一：双轴涡扇
# --------------------------------------------------------------------------

class TurboFanTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=(10, 4))
        self.app = app
        self.vars = {}
        self.entries = {}
        self.labels = {}
        self.flag_vars = {}
        self.design = None
        self._busy = False
        self._adv_shown = False
        self.status_msg = "就绪"
        self._build()
        self.recompute()

    # ------------------------------------------------------------ 布局
    def _build(self):
        self.columnconfigure(0, weight=0)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        left_holder = tk.Frame(self, bg=BG)
        left_holder.grid(row=0, column=0, sticky="nsw", padx=(0, 12))
        left_holder.columnconfigure(0, weight=1)
        left_holder.rowconfigure(0, weight=1)

        # 底部操作按钮常驻（不跟着参数区滚走）
        btns = tk.Frame(left_holder, bg=BG)
        btns.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.scroll = ScrollFrame(left_holder, width=360)
        self.scroll.grid(row=0, column=0, sticky="nsew")
        left = self.scroll.inner
        right = ttk.Frame(self)
        right.grid(row=0, column=1, sticky="nsew")

        # ---- 左：排气方式
        sec = Section(left, "排气方式")
        sec.pack(fill="x", pady=(0, 6))
        self.exhaust_mode = tk.StringVar(value="分开排气")
        for i, name in enumerate(("分开排气", "混合排气")):
            ttk.Radiobutton(sec.body, text=name, value=name,
                            variable=self.exhaust_mode,
                            command=self.recompute).grid(
                row=0, column=i, sticky="w", padx=(0, 14))

        # ---- 左：核心参数
        for group, items in FIELDS:
            _add_field_section(left, group, items, turbofan.DEFAULT, self.vars,
                               self.entries, self.labels, TF_TIPS)

        # ---- 左：高级参数（默认折叠）
        self.adv_btn = ttk.Button(left, text="▾ 显示高级参数", command=self._toggle_adv)
        self.adv_btn.pack(fill="x", pady=(0, 6))
        self.adv_frame = tk.Frame(left, bg=BG)
        for group, items in FIELDS_ADVANCED:
            _add_field_section(self.adv_frame, group, items, turbofan.DEFAULT, self.vars,
                               self.entries, self.labels, TF_TIPS)
        self.flag_vars["bp_on_lp_shaft"] = tk.BooleanVar(
            value=bool(turbofan.DEFAULT.get("bp_on_lp_shaft", True)))
        ttk.Checkbutton(self.adv_frame, text="增压级挂在低压轴上（bp_on_lp_shaft）",
                        variable=self.flag_vars["bp_on_lp_shaft"]).pack(anchor="w", pady=(0, 6))

        # ---- 左：按钮（建在 left_holder 的第 1 行，常驻底部）
        ttk.Button(btns, text="计算设计点 (F5)", style="Accent.TButton",
                   command=self.recompute).grid(row=0, column=0, sticky="ew", padx=(0, 3), pady=2)
        ttk.Button(btns, text="恢复默认", command=self.reset_cfg).grid(
            row=0, column=1, sticky="ew", padx=(3, 0), pady=2)
        ttk.Button(btns, text="生成全部图", command=self.make_figs).grid(
            row=1, column=0, sticky="ew", padx=(0, 3), pady=2)
        ttk.Button(btns, text="导出全部 CSV", command=self.export_csv).grid(
            row=1, column=1, sticky="ew", padx=(3, 0), pady=2)
        btns.columnconfigure(0, weight=1)
        btns.columnconfigure(1, weight=1)

        # ---- 右：标题 + 四张大数字
        self.caption = tk.Label(right, text="双轴涡扇 · 设计点", bg=BG, fg=TEXT,
                                anchor="w", font=(FONT_UI, 11, "bold"))
        self.caption.pack(anchor="w")

        cards = tk.Frame(right, bg=BG)
        cards.pack(fill="x", pady=(6, 2))
        self.cards = {}
        for i, (key, title, unit) in enumerate([
            ("F", "推力", "kN"),
            ("sfc", "耗油率", "kg/(N·h)"),
            ("B", "涵道比", "-"),
            ("OPR", "总增压比", "-"),
        ]):
            card = StatCard(cards, title, unit)
            card.grid(row=0, column=i, sticky="ew", padx=(0, 8) if i < 3 else 0)
            cards.columnconfigure(i, weight=1)
            self.cards[key] = card

        self.note = tk.Label(right, text="", bg=BG, fg=DANGER, anchor="w",
                             justify="left", wraplength=820, font=(FONT_UI, 9))
        self.note.pack(fill="x")

        # ---- 右：站位表
        tk.Label(right, text="站位参数", bg=BG, fg=TEXT, anchor="w",
                 font=(FONT_UI, 10, "bold")).pack(anchor="w", pady=(4, 2))
        wrap = ttk.Frame(right)
        wrap.pack(fill="both", expand=True)
        cols = ("站", "名称", "总温 T* (K)", "总压 p* (Pa)", "流量 (kg/s)")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", height=8)
        for c, w in zip(cols, (48, 300, 100, 110, 100)):
            self.tree.heading(c, text=c)
            self.tree.column(c, width=w, anchor="center" if c == "站" else "w")
        self.tree.tag_configure("odd", background="#f5f8fc")
        self.tree.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")

        # ---- 右：性能明细
        tk.Label(right, text="性能明细", bg=BG, fg=TEXT, anchor="w",
                 font=(FONT_UI, 10, "bold")).pack(anchor="w", pady=(6, 2))
        wrap2 = ttk.Frame(right)
        wrap2.pack(fill="both", expand=True)
        self.detail = ttk.Treeview(wrap2, columns=("指标", "数值"), show="headings",
                                   height=6)
        for c, w in zip(("指标", "数值"), (230, 200)):
            self.detail.heading(c, text=c)
            self.detail.column(c, width=w, anchor="w")
        self.detail.tag_configure("odd", background="#f5f8fc")
        self.detail.pack(side="left", fill="both", expand=True)
        sb2 = ttk.Scrollbar(wrap2, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=sb2.set)
        sb2.pack(side="right", fill="y")

        # ---- 右：提示（设计点 / 混合排气 / 非设计点警告）
        self.warn = tk.Text(right, height=3, font=(FONT_UI, 9), bg="#fffdf5",
                            fg="#7a5a00", relief="flat", wrap="word",
                            highlightthickness=1, highlightbackground=BORDER)
        self.warn.pack(fill="x", pady=(6, 0))

    def _toggle_adv(self):
        if self._adv_shown:
            self.adv_frame.pack_forget()
            self.adv_btn.config(text="▾ 显示高级参数")
        else:
            self.adv_frame.pack(fill="x", before=self.adv_btn)
            self.adv_btn.config(text="▴ 收起高级参数")
        self._adv_shown = not self._adv_shown
        self.after_idle(self.scroll.refresh)

    # ------------------------------------------------------------ 参数读写
    def read_cfg(self):
        for e in self.entries.values():
            e.configure(style="TEntry")
        cfg = {}
        for k, var in self.vars.items():
            s = var.get().strip()
            try:
                v = float(s)
            except ValueError:
                self.entries[k].configure(style="Bad.TEntry")
                raise ValueError("「%s」不是数字：「%s」" % (self.labels[k], s))
            if not math.isfinite(v):
                self.entries[k].configure(style="Bad.TEntry")
                raise ValueError("「%s」不是有限数：「%s」" % (self.labels[k], s))
            cfg[k] = v
        for k, var in self.flag_vars.items():
            cfg[k] = bool(var.get())
        return cfg

    def reset_cfg(self):
        for k, var in self.vars.items():
            var.set(_value_str(turbofan.DEFAULT.get(k, 0)))
        for k, var in self.flag_vars.items():
            var.set(bool(turbofan.DEFAULT.get(k, True)))
        self.recompute()

    def save_cfg(self):
        p = filedialog.asksaveasfilename(defaultextension=".json",
                                         initialfile="涡扇参数.json",
                                         filetypes=[("JSON", "*.json")])
        if not p:
            return
        try:
            cfg = self.read_cfg()
        except ValueError as exc:
            self._fail(str(exc))
            return
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2, ensure_ascii=False)
        self._status("已保存参数：%s" % os.path.basename(p))

    def load_cfg(self):
        p = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not p:
            return
        with open(p, encoding="utf-8") as fh:
            cfg = json.load(fh)
        hit = 0
        for k, v in cfg.items():
            if k in self.vars:
                self.vars[k].set(str(v))
                hit += 1
            elif k in self.flag_vars:
                self.flag_vars[k].set(bool(v))
                hit += 1
        if not hit:
            self._fail("这个 JSON 里没有能识别的涡扇参数")
            return
        self.recompute()
        self._status("已读入参数：%s（%d 项）" % (os.path.basename(p), hit))

    def apply_params(self, cfg):
        for k, v in cfg.items():
            if k in self.vars:
                self.vars[k].set(str(v))
            elif k in self.flag_vars:
                self.flag_vars[k].set(bool(v))

    # ------------------------------------------------------------ 提示
    def _status(self, msg):
        self.status_msg = msg
        self.app.set_status(msg)

    def _fail(self, msg):
        self.note.config(text="⚠ " + msg)
        self._status("⚠ " + msg)

    def _clear(self):
        self.note.config(text="")
        self.warn.delete("1.0", "end")

    # ------------------------------------------------------------ 计算
    def _mixed_exhaust(self, d):
        """按混合排气重算同一设计点的推力与耗油率（沿用原口径）"""
        from engine import mixing
        c, st, fl = d["输入"], d["站位"], d["来流"]
        r = mixing.best_mixed_thrust(
            qm_core_g=st["6"]["qm"], t_core_t=st["6"]["T*"], p_core_t=st["6"]["p*"],
            qm_bp=st["13"]["qm"], t_bp_t=st["13"]["T*"], p_bp_t=st["13"]["p*"],
            pa=fl["p0"], qm_in=c["qm"] * (1.0 + c["B"]), v0=fl["V0"],
            sigma_e=c["sigma_e_core"], sigma_mix=0.98,
        )
        fuel = d["性能"]["燃油流量"]
        return {
            "F": r["F"],
            "sfc": 3600.0 * fuel / r["F"] if r["F"] > 0 else float("nan"),
            "p_m": r["混合"]["p_m"],
            "p_m*": r["混合"]["p_m*"],
            "V_e": r["喷管"]["V"],
            "A_e": r["A_e"],
            "壅塞": r["喷管"]["壅塞"],
        }

    def recompute(self):
        """设计点重算——这条路径很快（毫秒级），可以在主线程里直接跑"""
        try:
            cfg = self.read_cfg()
        except ValueError as exc:
            self._fail(str(exc))
            return
        try:
            turbofan.set_active_config(cfg)
            d = turbofan.design_point(cfg)
        except Exception as exc:
            self._fail("计算失败：%s" % exc)
            return
        self._clear()
        self.design = d
        p = d["性能"]

        mode = self.exhaust_mode.get()
        mixed = None
        if mode == "混合排气":
            try:
                mixed = self._mixed_exhaust(d)
            except Exception as exc:      # 混合排气有独立的热力学上限
                mixed = {"错误": str(exc)}

        f_main = mixed["F"] if mixed and "F" in mixed else p["F"]
        sfc_main = mixed["sfc"] if mixed and "sfc" in mixed else p["sfc"]

        self.cards["F"].set("%.2f" % (f_main / 1000.0))
        self.cards["sfc"].set("%.4f" % sfc_main)
        self.cards["B"].set("%.2f" % p["涵道比"])
        self.cards["OPR"].set("%.2f" % p["总增压比"])
        self.caption.config(text="双轴涡扇 · 设计点 · %s" % mode)

        # 站位表
        self.tree.delete(*self.tree.get_children())
        for i, (k, st) in enumerate(d["站位"].items()):
            self.tree.insert("", "end", values=(
                k,
                turbofan.STATION_LABELS.get(k, ""),
                "%.1f" % st.get("T*", float("nan")),
                "%.0f" % st.get("p*", float("nan")),
                ("%.1f" % st["qm"]) if "qm" in st else "",
            ), tags=("odd",) if i % 2 else ())

        # 性能明细：用结果字典里真实存在的键（旧版写死的一批键早已改名）
        self.detail.delete(*self.detail.get_children())
        for i, (k, v) in enumerate(p.items()):
            if isinstance(v, (int, float, bool)):
                self.detail.insert("", "end", values=(k, _fmt_value(v)),
                                   tags=("odd",) if i % 2 else ())

        # 提示区
        lines = []
        for w in d.get("警告", []):
            lines.append("⚠ " + w)
        if mixed is not None:
            if "F" in mixed:
                lines.append("混合排气方案：总推力 %.1f N，sfc %.4f，出口速度 %.1f m/s，出口面积 %.4f m²，%s"
                             % (mixed["F"], mixed["sfc"], mixed["V_e"], mixed["A_e"],
                                "壅塞" if mixed["壅塞"] else "亚临界"))
            else:
                lines.append("混合排气无法计算：%s" % mixed.get("错误", "未知"))
        # 非设计点回代，把那里攒下的提示也摆出来
        try:
            ov = offdesign.solve(d, d["输入"]["H"], d["输入"]["Ma0"], d["输入"]["T45"])
            for w in ov.get("警告", []):
                lines.append("⚠ " + w)
        except Exception as exc:
            lines.append("⚠ 非设计点：%s" % str(exc)[-70:])
        self.warn.insert("end", "\n".join(lines) if lines else "设计点无警告。")

        tag = "混合排气" if (mixed and "F" in mixed) else "分开排气"
        self._status("计算完成（%s）  OPR=%.2f  F=%.2f kN" % (tag, p["总增压比"], f_main / 1000.0))

    # ------------------------------------------------------------ 后台重活
    def run_bg(self, fn, done_msg=None):
        """所有耗时的活都丢到线程里，避免界面假死"""
        if self._busy:
            return
        self._busy = True
        self._status("运行中…")

        def worker():
            ok = True
            try:
                ret = fn()
                msg = ret if isinstance(ret, str) else (done_msg or "完成")
            except Exception as exc:
                ok = False
                msg = "失败：%s" % exc
                traceback.print_exc()

            def finish():
                self._status(msg)
                self._busy = False
                try:
                    if ok:
                        messagebox.showinfo("完成", msg)
                    else:
                        messagebox.showerror("失败", msg)
                except Exception:
                    pass
            self.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    def make_figs(self):
        def job():
            from plots import figures_core, figures_extra
            ok, skipped = 0, []
            for fn in figures_core.ALL_CORE + figures_extra.ALL_EXTRA:
                try:
                    fn()
                    ok += 1
                except Exception as exc:
                    skipped.append("%s: %s" % (fn.__name__, str(exc)[-60:]))
            os.makedirs(os.path.join(OUT, "figs"), exist_ok=True)
            msg = "已生成 %d 张图，输出目录 out/figs/" % ok
            if skipped:
                msg += "\n\n跳过 %d 张（这些构型算不出有效解，属模型边界）：\n" % len(skipped)
                msg += "\n".join(skipped[:5])
            return msg
        self.run_bg(job, "出图完成")

    def export_csv(self):
        def job():
            import cli
            ok, bad = 0, []
            os.makedirs(cli.OUT, exist_ok=True)
            for name, maker in cli.EXPORT_GROUPS:
                try:
                    cli.write_group(name, maker())
                    ok += 1
                except Exception as exc:
                    bad.append("%s: %s" % (name, str(exc)[-50:]))
            try:
                cli.write_2d()
                ok += 1
            except Exception as exc:
                bad.append("09_压比二维: " + str(exc)[-40:])
            msg = "已导出 %d 个 CSV → out/" % ok
            if bad:
                msg += "\n\n跳过 %d 个：\n" % len(bad) + "\n".join(bad)
            return msg
        self.run_bg(job, "导出完成")


# --------------------------------------------------------------------------
# 页签二：单轴涡喷（教材 11.2）
# --------------------------------------------------------------------------

class TurbojetTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=(10, 4))
        self.app = app
        self.vars = {}
        self.entries = {}
        self.labels = {}
        self.design = None
        self.status_msg = "就绪"
        self._build()
        self.recompute()

    def _build(self):
        self.columnconfigure(0, weight=0)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        left_holder = tk.Frame(self, bg=BG)
        left_holder.grid(row=0, column=0, sticky="nsw", padx=(0, 12))
        left_holder.columnconfigure(0, weight=1)
        left_holder.rowconfigure(0, weight=1)
        btns = tk.Frame(left_holder, bg=BG)
        btns.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.scroll = ScrollFrame(left_holder, width=360)
        self.scroll.grid(row=0, column=0, sticky="nsew")
        left = self.scroll.inner
        right = ttk.Frame(self)
        right.grid(row=0, column=1, sticky="nsew")

        defaults = dict(turbojet.GOLDEN_INPUT)
        for group, items in TURBOJET_FIELDS:
            _add_field_section(left, group, items, defaults, self.vars,
                               self.entries, self.labels, TJ_TIPS)

        tk.Label(left, text="默认值 = 教材 11.2 原题（golden case）", bg=BG,
                 fg=MUTED, font=(FONT_UI, 9)).pack(anchor="w", pady=(0, 4))

        # 底部常驻操作按钮（建在 left_holder 的第 1 行）
        ttk.Button(btns, text="计算设计点 (F5)", style="Accent.TButton",
                   command=self.recompute).grid(row=0, column=0, sticky="ew", padx=(0, 3), pady=2)
        ttk.Button(btns, text="恢复教材算例", command=self.reset_cfg).grid(
            row=0, column=1, sticky="ew", padx=(3, 0), pady=2)
        ttk.Button(btns, text="导出结果 CSV", command=self.export_csv).grid(
            row=1, column=0, sticky="ew", padx=(0, 3), pady=2)
        ttk.Button(btns, text="保存参数…", command=self.save_cfg).grid(
            row=1, column=1, sticky="ew", padx=(3, 0), pady=2)
        ttk.Button(btns, text="读取参数…", command=self.load_cfg).grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=2)
        btns.columnconfigure(0, weight=1)
        btns.columnconfigure(1, weight=1)

        # ---- 右：标题 + 卡片
        self.caption = tk.Label(right, text="单轴涡喷 · 教材 11.2 设计点", bg=BG,
                                fg=TEXT, anchor="w", font=(FONT_UI, 11, "bold"))
        self.caption.pack(anchor="w")

        cards = tk.Frame(right, bg=BG)
        cards.pack(fill="x", pady=(6, 2))
        self.cards = {}
        for i, (key, title, unit) in enumerate([
            ("F", "推力", "kN"),
            ("sfc", "耗油率", "kg/(N·h)"),
            ("Fs", "单位推力 Fs", "N·s/kg"),
            ("V5", "喷口速度 V5", "m/s"),
        ]):
            card = StatCard(cards, title, unit)
            card.grid(row=0, column=i, sticky="ew", padx=(0, 8) if i < 3 else 0)
            cards.columnconfigure(i, weight=1)
            self.cards[key] = card

        self.note = tk.Label(right, text="", bg=BG, fg=DANGER, anchor="w",
                             justify="left", wraplength=820, font=(FONT_UI, 9))
        self.note.pack(fill="x")

        # ---- 右：教材对照
        tk.Label(right, text="教材 11.2 对照（教材印值与本程序）", bg=BG, fg=TEXT,
                 anchor="w", font=(FONT_UI, 10, "bold")).pack(anchor="w", pady=(4, 2))
        cols = ("指标", "单位", "教材值", "本程序", "偏差")
        self.bench = ttk.Treeview(right, columns=cols, show="headings", height=5)
        for c, w in zip(cols, (120, 70, 90, 100, 80)):
            self.bench.heading(c, text=c)
            self.bench.column(c, width=w, anchor="w")
        self.bench.tag_configure("odd", background="#f5f8fc")
        self.bench.pack(fill="x")

        # ---- 右：站位
        tk.Label(right, text="站位参数（涡喷 1-2-3-4-5 编号）", bg=BG, fg=TEXT,
                 anchor="w", font=(FONT_UI, 10, "bold")).pack(anchor="w", pady=(6, 2))
        wrap = ttk.Frame(right)
        wrap.pack(fill="both", expand=True)
        cols = ("站", "名称", "总温 T* (K)", "总压 p* (Pa)", "V5 (m/s)")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", height=5)
        for c, w in zip(cols, (48, 260, 100, 110, 90)):
            self.tree.heading(c, text=c)
            self.tree.column(c, width=w, anchor="center" if c == "站" else "w")
        self.tree.tag_configure("odd", background="#f5f8fc")
        self.tree.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")

        # ---- 右：明细
        tk.Label(right, text="性能明细", bg=BG, fg=TEXT, anchor="w",
                 font=(FONT_UI, 10, "bold")).pack(anchor="w", pady=(6, 2))
        wrap2 = ttk.Frame(right)
        wrap2.pack(fill="both", expand=True)
        self.detail = ttk.Treeview(wrap2, columns=("指标", "数值"), show="headings",
                                   height=4)
        for c, w in zip(("指标", "数值"), (230, 200)):
            self.detail.heading(c, text=c)
            self.detail.column(c, width=w, anchor="w")
        self.detail.tag_configure("odd", background="#f5f8fc")
        self.detail.pack(side="left", fill="both", expand=True)
        sb2 = ttk.Scrollbar(wrap2, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=sb2.set)
        sb2.pack(side="right", fill="y")

        self.warn = tk.Text(right, height=2, font=(FONT_UI, 9), bg="#fffdf5",
                            fg="#7a5a00", relief="flat", wrap="word",
                            highlightthickness=1, highlightbackground=BORDER)
        self.warn.pack(fill="x", pady=(6, 0))

    # ------------------------------------------------------------ 参数
    def read_cfg(self):
        for e in self.entries.values():
            e.configure(style="TEntry")
        cfg = {}
        for k, var in self.vars.items():
            s = var.get().strip()
            try:
                v = float(s)
            except ValueError:
                self.entries[k].configure(style="Bad.TEntry")
                raise ValueError("「%s」不是数字：「%s」" % (self.labels[k], s))
            if not math.isfinite(v):
                self.entries[k].configure(style="Bad.TEntry")
                raise ValueError("「%s」不是有限数：「%s」" % (self.labels[k], s))
            cfg[k] = v
        return cfg

    def reset_cfg(self):
        for k, var in self.vars.items():
            var.set(_value_str(turbojet.GOLDEN_INPUT.get(k, 0)))
        self.recompute()

    def save_cfg(self):
        p = filedialog.asksaveasfilename(defaultextension=".json",
                                         initialfile="涡喷参数.json",
                                         filetypes=[("JSON", "*.json")])
        if not p:
            return
        try:
            cfg = self.read_cfg()
        except ValueError as exc:
            self._fail(str(exc))
            return
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2, ensure_ascii=False)
        self._status("已保存参数：%s" % os.path.basename(p))

    def load_cfg(self):
        p = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not p:
            return
        with open(p, encoding="utf-8") as fh:
            cfg = json.load(fh)
        hit = 0
        for k, v in cfg.items():
            if k in self.vars:
                self.vars[k].set(str(v))
                hit += 1
        if not hit:
            self._fail("这个 JSON 里没有能识别的涡喷参数")
            return
        self.recompute()
        self._status("已读入参数：%s（%d 项）" % (os.path.basename(p), hit))

    def apply_params(self, cfg):
        for k, v in cfg.items():
            if k in self.vars:
                self.vars[k].set(str(v))

    # ------------------------------------------------------------ 提示
    def _status(self, msg):
        self.status_msg = msg
        self.app.set_status(msg)

    def _fail(self, msg):
        self.note.config(text="⚠ " + msg)
        self._status("⚠ " + msg)

    # ------------------------------------------------------------ 计算
    def recompute(self):
        try:
            cfg = self.read_cfg()
        except ValueError as exc:
            self._fail(str(exc))
            return
        try:
            d = turbojet.design_point(cfg)
        except Exception as exc:
            self._fail("计算失败：%s" % exc)
            return
        self.note.config(text="")
        self.design = d
        p, st = d["性能"], d["站位"]

        self.cards["F"].set("%.2f" % (p["F"] / 1000.0))
        self.cards["sfc"].set("%.4f" % p["sfc"])
        self.cards["Fs"].set("%.1f" % p["Fs"])
        self.cards["V5"].set("%.1f" % st["V5"])
        self.caption.config(text="单轴涡喷 · 教材 11.2 设计点（固定比热容 + 焓表油气比）")

        # 教材对照
        self.bench.delete(*self.bench.get_children())
        for i, (name, unit, book, get, nd) in enumerate(BOOK_ITEMS):
            got = get(p, st)
            dev = (got - book) / book * 100.0
            self.bench.insert("", "end", values=(
                name, unit, ("%.*f" % (nd, book)), ("%.*f" % (nd, got)),
                "%+.2f%%" % dev), tags=("odd",) if i % 2 else ())

        # 站位
        self.tree.delete(*self.tree.get_children())
        for i, (key, name, tk_, pk_) in enumerate(TJ_STATIONS):
            self.tree.insert("", "end", values=(
                key, name,
                "%.1f" % st.get(tk_, float("nan")),
                "%.0f" % st.get(pk_, float("nan")),
                ("%.1f" % st["V5"]) if key == "5" else "",
            ), tags=("odd",) if i % 2 else ())

        # 明细
        self.detail.delete(*self.detail.get_children())
        for i, (k, v) in enumerate(p.items()):
            if isinstance(v, (int, float, bool)):
                self.detail.insert("", "end", values=(k, _fmt_value(v)),
                                   tags=("odd",) if i % 2 else ())

        # 提示
        tips = []
        from engine import gasdynamics, gases
        pi_cr = gasdynamics.critical_pressure_ratio(gases.GAMMA_GAS)
        tips.append("喷管状态：%s（落压比 π_b = %.3f，临界压比 %.3f）"
                    % ("壅塞" if p["壅塞"] else "亚临界", p["π_b"], pi_cr))
        tips.append("动量法 / 函数法推力：%.1f / %.1f N（两者必须一致）；0.23%% 的偏差来自教材把 T2*=607.3 K 圆整为 607 K"
                    % (p["F_动量法"], p["F_函数法"]))
        self.warn.delete("1.0", "end")
        self.warn.insert("end", "\n".join(tips))

        self._status("计算完成  单轴涡喷  F=%.2f kN  sfc=%.4f  V5=%.1f m/s"
                     % (p["F"] / 1000.0, p["sfc"], st["V5"]))

    # ------------------------------------------------------------ 导出
    def export_csv(self):
        if self.design is None:
            self._fail("还没有可导出的结果，先点「计算设计点」")
            return
        p = filedialog.asksaveasfilename(defaultextension=".csv",
                                         initialfile="单轴涡喷_设计点.csv",
                                         filetypes=[("CSV", "*.csv")])
        if not p:
            return
        write_turbojet_csv(p, self.design)
        self._status("已导出：%s" % os.path.basename(p))


def write_turbojet_csv(path, result):
    """把单轴涡喷设计点结果写成 CSV（UTF-8 BOM，Excel 可直接打开）。"""
    p, st = result["性能"], result["站位"]
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["单轴涡喷设计点（教材 11.2 口径）"])
        w.writerow(["站位", "名称", "总温 T* (K)", "总压 p* (Pa)"])
        for key, name, tk_, pk_ in TJ_STATIONS:
            w.writerow([key, name, "%.4f" % st[tk_], "%.2f" % st[pk_]])
        w.writerow(["5", "喷口静压 p5 (Pa)", "%.4f" % st["p5"], ""])
        w.writerow(["5", "喷口速度 V5 (m/s)", "%.4f" % st["V5"], ""])
        w.writerow([])
        w.writerow(["性能", "数值", "单位"])
        w.writerow(["推力 F", "%.4f" % p["F"], "N"])
        w.writerow(["单位推力 Fs", "%.6f" % p["Fs"], "N·s/kg"])
        w.writerow(["耗油率 sfc", "%.6f" % p["sfc"], "kg/(N·h)"])
        w.writerow(["油气比 f", "%.8f" % p["f"], "-"])
        w.writerow(["涡轮落压比 π_T", "%.6f" % p["π_T"], "-"])
        w.writerow(["喷口面积 A5", "%.8f" % p["A5"], "m²"])
        w.writerow(["喷管壅塞", "是" if p["壅塞"] else "否", ""])
        w.writerow(["推力（动量法）", "%.4f" % p["F_动量法"], "N"])
        w.writerow(["推力（函数法）", "%.4f" % p["F_函数法"], "N"])
        w.writerow([])
        w.writerow(["输入参数", "数值"])
        for k, v in result["输入"].items():
            w.writerow([k, v])


# --------------------------------------------------------------------------
# 主窗口
# --------------------------------------------------------------------------

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE + "  v" + APP_VERSION)
        self.configure(bg=BG)
        _setup_style(self)

        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = min(1320, max(sw - 40, 900))
        h = min(1020, max(sh - 80, 640))
        x = max((sw - w) // 2, 0)
        y = max((sh - h) // 2 - 10, 0)
        self.geometry("%dx%d+%d+%d" % (w, h, x, y))
        self.minsize(min(1080, w), min(680, h))

        self._build_header()
        self._build_menu()

        self.status_var = tk.StringVar(value="就绪")
        bar = tk.Frame(self, bg=BG)
        bar.pack(side="bottom", fill="x", padx=14, pady=(0, 3))
        self.status_lbl = tk.Label(bar, textvariable=self.status_var, bg=BG,
                                   fg="#475569", anchor="w", font=(FONT_UI, 9))
        self.status_lbl.pack(side="left")
        tk.Label(bar, text="F5 计算 · Ctrl+1 双轴涡扇 · Ctrl+2 单轴涡喷",
                 bg=BG, fg="#94a3b8", font=(FONT_UI, 9)).pack(side="right")

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(4, 2))
        self.tabs = [TurboFanTab(self.notebook, self), TurbojetTab(self.notebook, self)]
        self.notebook.add(self.tabs[0], text="  双轴涡扇  ")
        self.notebook.add(self.tabs[1], text="  单轴涡喷  ")
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self.bind("<F5>", lambda e: self.current_tab().recompute())
        self.bind("<Control-Key-1>", lambda e: self.notebook.select(0))
        self.bind("<Control-Key-2>", lambda e: self.notebook.select(1))
        self.bind_all("<MouseWheel>", self._on_wheel)
        self._fit_heights(h)

    def _fit_heights(self, target_h):
        """窗口不高时，先把两张表的高度往下收，别让底部提示区被切掉。

        注意量的是 notebook 的请求高度：收表高以后 ttk.Notebook 的请求高度会变，
        但 toplevel 的 winfo_reqheight 在显式 geometry 下不跟着动。
        """
        self.update_idletasks()
        chrome = max(self.winfo_reqheight() - self.notebook.winfo_reqheight(), 0)
        for _ in range(200):
            self.update_idletasks()
            if chrome + self.notebook.winfo_reqheight() <= target_h:
                break
            shrunk = False
            for tab in getattr(self, "tabs", []):
                for nm in ("detail", "tree"):
                    tw = getattr(tab, nm, None)
                    if tw is not None and int(tw.cget("height")) > 4:
                        tw.configure(height=int(tw.cget("height")) - 1)
                        shrunk = True
            if not shrunk:
                for tab in getattr(self, "tabs", []):
                    if int(tab.warn.cget("height")) > 1:
                        tab.warn.configure(height=int(tab.warn.cget("height")) - 1)
                        shrunk = True
            if not shrunk:
                break

    def _build_header(self):
        hdr = tk.Frame(self, bg=HEADER_BG)
        hdr.pack(side="top", fill="x")
        box = tk.Frame(hdr, bg=HEADER_BG)
        box.pack(side="left", padx=18, pady=6)
        tk.Label(box, text=APP_TITLE, bg=HEADER_BG, fg="#ffffff",
                 font=(FONT_UI, 15, "bold")).pack(anchor="w")
        tk.Label(box, text="双轴涡扇（分开 / 混合排气） · 单轴涡喷（教材 11.2 golden case）",
                 bg=HEADER_BG, fg="#b9cde3", font=(FONT_UI, 9)).pack(anchor="w")
        tk.Label(hdr, text="v" + APP_VERSION, bg=HEADER_BG, fg="#b9cde3",
                 font=(FONT_UI, 9)).pack(side="right", padx=18)

    def _build_menu(self):
        m = tk.Menu(self)
        f = tk.Menu(m, tearoff=0)
        f.add_command(label="保存当前页参数到 JSON…", command=self.save_cfg)
        f.add_command(label="从 JSON 读取当前页参数…", command=self.load_cfg)
        f.add_separator()
        f.add_command(label="退出", command=self.destroy)
        m.add_cascade(label="文件", menu=f)

        r = tk.Menu(m, tearoff=0)
        r.add_command(label="计算当前页 (F5)", command=lambda: self.current_tab().recompute())
        r.add_command(label="恢复当前页默认值", command=lambda: self.current_tab().reset_cfg())
        r.add_separator()
        r.add_command(label="生成全部 20 张图（双轴涡扇）",
                      command=lambda: self.tabs[0].make_figs())
        r.add_command(label="导出全部 CSV（双轴涡扇）",
                      command=lambda: self.tabs[0].export_csv())
        m.add_cascade(label="运行", menu=r)

        h = tk.Menu(m, tearoff=0)
        h.add_command(label="关于", command=self.about)
        m.add_cascade(label="帮助", menu=h)
        self.config(menu=m)

    def _on_tab_changed(self, _event=None):
        if hasattr(self, "tabs"):
            self.set_status(self.current_tab().status_msg)

    def current_tab(self):
        idx = self.notebook.index(self.notebook.select())
        return self.tabs[idx]

    def select_tab(self, name):
        self.notebook.select(1 if name == "turbojet" else 0)

    def set_status(self, msg):
        self.status_var.set(msg)

    def _on_wheel(self, event):
        for tab in self.tabs:
            try:
                if tab.scroll.contains(event.x_root, event.y_root):
                    tab.scroll.scroll(event.delta)
                    return
            except Exception:
                pass

    def save_cfg(self):
        self.current_tab().save_cfg()

    def load_cfg(self):
        self.current_tab().load_cfg()

    def apply_params(self, cfg):
        self.current_tab().apply_params(cfg)
        self.current_tab().recompute()

    def about(self):
        messagebox.showinfo(
            "关于",
            "%s  v%s\n\n"
            "· 双轴涡扇：大涵道比、双轴、分开/混合排气设计点\n"
            "· 单轴涡喷：教材 11.2 单轴涡喷设计点（golden case，F=36 495 N）\n\n"
            "计算核位于 engine/，本面板只是输入输出。\n"
            "F5 重算当前页；Ctrl+1 / Ctrl+2 切换页签。" % (APP_TITLE, APP_VERSION))


# --------------------------------------------------------------------------
# 无人值守验收（截图 / 自检）
# --------------------------------------------------------------------------

def _enable_dpi_awareness():
    """让进程自己处理高 DPI（否则截图 / 尺寸都会被系统虚拟放大）"""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _snap(app, path):
    from PIL import ImageGrab
    app.update_idletasks()
    app.update()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    x, y = app.winfo_rootx(), app.winfo_rooty()
    w, h = app.winfo_width(), app.winfo_height()
    box = (max(x - 6, 0), max(y - 6, 0), x + w + 6, y + h + 6)
    ImageGrab.grab(bbox=box).save(path)
    print("screenshot -> %s  box=%s  win=%dx%d" % (path, box, w, h))
    app.destroy()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--shot", help="截图到这个路径后自动退出（验收界面用）")
    ap.add_argument("--tab", choices=["turbofan", "turbojet"], default="turbofan",
                    help="启动时选定的页签（验收截图用）")
    ap.add_argument("--mode", choices=["分开排气", "混合排气"],
                    help="涡扇页启动时选定的排气方式")
    ap.add_argument("--selftest", action="store_true",
                    help="无人值守自检：跑一遍导出，结果写 out/selftest.log")
    ap.add_argument("--params",
                    help='当前页启动参数覆盖（JSON），例如 {"H":4,"Ma0":0.5,"qm":50}')
    a = ap.parse_args(argv)

    _enable_dpi_awareness()
    app = App()
    app.select_tab(a.tab)
    if a.mode and a.tab == "turbofan":
        app.tabs[0].exhaust_mode.set(a.mode)
        app.tabs[0].recompute()
    if a.params:
        try:
            app.apply_params(json.loads(a.params))
        except Exception as exc:
            print("--params 处理失败:", exc)

    if a.selftest:
        import cli
        log = []
        try:
            os.makedirs(cli.OUT, exist_ok=True)
            for name, maker in cli.EXPORT_GROUPS:
                try:
                    cli.write_group(name, maker())
                    log.append("OK   %s" % name)
                except Exception as exc:
                    log.append("FAIL %s: %s" % (name, exc))
            try:
                cli.write_2d()
                log.append("OK   09_压比二维.csv")
            except Exception as exc:
                log.append("FAIL 09: %s" % exc)
        except Exception as exc:
            log.append("FATAL %s" % exc)
        try:
            r = turbojet.design_point()
            log.append("OK   turbojet: F=%.2f N  sfc=%.5f  V5=%.2f m/s"
                       % (r["性能"]["F"], r["性能"]["sfc"], r["站位"]["V5"]))
        except Exception as exc:
            log.append("FAIL turbojet: %s" % exc)
        log.append("INFO app=%s v%s tabs=%s"
                   % (APP_TITLE, APP_VERSION, [t.winfo_class() for t in app.tabs]))
        os.makedirs("out", exist_ok=True)
        with open(os.path.join("out", "selftest.log"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(log))
        app.destroy()
        return

    if a.shot:
        app.overrideredirect(True)
        sw, sh = app.winfo_screenwidth(), app.winfo_screenheight()
        w = min(1320, max(sw - 40, 900))
        h = min(1020, max(sh - 60, 640))
        app.geometry("%dx%d+%d+%d" % (w, h, max(sw - w - 10, 0), max(sh - h - 10, 0)))
        app.attributes("-topmost", True)
        app.update()
        app.after(1200, lambda: _snap(app, a.shot))

    app.mainloop()


if __name__ == "__main__":
    main()
