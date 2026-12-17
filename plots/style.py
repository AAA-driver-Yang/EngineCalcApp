"""绘图的公共设置

Windows 上中文字体的三个坑，这里一次性解决：
  1. 默认字体没有中文字形 → 全部变成方框，必须显式指定 SimHei
  2. 负号会显示成方框 → axes.unicode_minus = False
  3. 用 Agg 后端，避免在没有显示器的环境下报错（本机是无人值守跑批）
"""

import os

import matplotlib

matplotlib.use("Agg")           # 必须在 pyplot 之前设

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import rcParams  # noqa: E402

rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "SimSun"]
rcParams["axes.unicode_minus"] = False
rcParams["figure.dpi"] = 110
rcParams["savefig.dpi"] = 160
rcParams["savefig.bbox"] = "tight"
rcParams["axes.grid"] = True
rcParams["grid.alpha"] = 0.30
rcParams["axes.titlesize"] = 13
rcParams["axes.labelsize"] = 11

FIGDIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "figs")

# 一套克制的配色，报告打印成黑白也还能分得开
C = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#17becf"]


# 热力图专用配色：白 → 蓝 → 绿 → 黄 → 红（数值从低到高）
#
# 为什么不用 matplotlib 自带的 RdYlBu：它的低端是深蓝、高端深红，中间一大段
# 浅黄几乎分不出层次；而且两端太暗，白色等值线压在上面看不清。
# 这条自定义色带把「白」放在最低端（无推力/无解区附近），视觉上更接近
# 「没有 → 有 → 很强」的直觉，四个色阶也都拉得开。
_HEAT_COLORS = ["#FFFFFF", "#2196F3", "#4CAF50", "#FFEB3B", "#F44336"]


def heat_cmap():
    """红-黄-绿-蓝-白 热力图配色（低值白，高值红）"""
    import matplotlib as mpl
    cmap = mpl.colors.LinearSegmentedColormap.from_list("jf_heat", _HEAT_COLORS, N=256)
    cmap.set_bad("#d9d9d9")     # 无解区涂灰，跟「推力很低=白」区分开
    return cmap


def new(w=6.4, h=4.4):
    fig, ax = plt.subplots(figsize=(w, h))
    return fig, ax


def save(fig, name):
    os.makedirs(FIGDIR, exist_ok=True)
    path = os.path.join(FIGDIR, name)
    fig.savefig(path)
    plt.close(fig)
    return path


def annotate_extreme(ax, xs, ys, label="极小值", color=None):
    """标出曲线上的极值点——报告里每个结论都要能指到图上某一点"""
    pts = [(x, y) for x, y in zip(xs, ys) if y == y]  # 剔 NaN
    if not pts:
        return None
    x0, y0 = min(pts, key=lambda t: t[1])
    ax.plot([x0], [y0], "o", ms=6, color=color or C[1], zorder=5)
    ax.annotate(f"{label}\n({x0:.0f}, {y0:.4g})", xy=(x0, y0),
                xytext=(10, 18), textcoords="offset points",
                fontsize=9, color=color or C[1],
                arrowprops=dict(arrowstyle="->", color=color or C[1], lw=0.8))
    return x0, y0
