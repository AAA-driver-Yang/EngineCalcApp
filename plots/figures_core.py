"""图 1-10：循环、站位、敏感性、特性曲线

每张图的标题里都写清楚「这张图想说明什么」，画图不是凑数——
报告里每张图都要能回答一个问题。
"""

import math

import matplotlib.pyplot as plt
import numpy as np

from engine import atmos, gases, sensitivity, turbofan
from plots.style import C, annotate_extreme, new, save


def fig09b_speed_thrust(rows=None, cfg=None):
    """固定巡航高度和涡轮前温度，按马赫数采样净推力。"""
    config = turbofan.design_point(cfg)["输入"]
    if rows is None:
        rows = sensitivity.sweep_Ma([i / 40 for i in range(37)], cfg=config)
    mach = np.array([row["Ma"] for row in rows])
    thrust = np.array([row["F"] / 1000 for row in rows])
    edges = np.r_[mach[0], (mach[1:] + mach[:-1]) / 2, mach[-1]]
    sound_speed = atmos.flight_conditions(config["H"], 1.0)["V0"]
    fig, ax = plt.subplots(figsize=(8.6, 3.0), layout="constrained")
    cmap = plt.get_cmap("cividis").with_extremes(bad="#d9d9d9")
    heat = ax.pcolormesh(edges, [0, 1], np.ma.masked_invalid(thrust[None, :]), cmap=cmap)
    ax.set(xlim=(mach[0], mach[-1]), yticks=[], xlabel="飞行马赫数 $Ma_0$")
    ax.grid(False)
    ax.set_xticks(np.arange(10) / 10)
    top = ax.secondary_xaxis("top", functions=(lambda m: m * sound_speed,
                                                lambda v: v / sound_speed))
    top.set_xlabel("飞行速度 $V_0$ [m/s]")
    top.set_xticks(np.arange(0, mach[-1] * sound_speed, 50))
    design_mach = config["Ma0"]
    if mach[0] <= design_mach <= mach[-1]:
        ax.axvline(design_mach, color="white", lw=1.1, ls="--")
        ax.text(design_mach - 0.02, 0.5, "设计点", ha="right", va="center",
                color="white", fontsize=9)
    fig.colorbar(heat, ax=ax, label="净推力 F [kN]", pad=0.025)
    fig.suptitle(f"巡航高度速度–推力热力图（H = {config['H']:.2f} km，"
                 f"燃烧室出口 {config['T45']:.0f} K）")
    return save(fig, "fig09b_速度马赫数推力热力图.png")


def _stations_ts(st: dict):
    """把设计点站位串成 T-s 折线。

    熵从站位 2 起累计：ds = cp·ln(Ti/Ti-1) − R·ln(pi/pi-1)
    cp 在燃烧室出口之后换成燃气值——这一步不做，T-s 图上的涡轮段会画错斜率。
    """
    seq = [("2", "进气道出口"), ("22", "风扇出口"), ("3", "增压级出口"),
           ("4", "高压压气机出口"), ("45", "燃烧室出口"), ("4a", "导向器后掺混"),
           ("5", "高压涡轮出口"), ("4c", "低压涡轮进口"), ("6", "低压涡轮出口")]
    keys = [k for k, _ in seq]
    T = [st[k]["T*"] for k in keys]
    p = [st[k]["p*"] for k in keys]
    s = [0.0]
    for i in range(1, len(keys)):
        cp = gases.CP_GAS if i >= 4 else gases.CP_AIR
        # gases.R 是 287 J/(kg·K)，而 cp 是 1.005 kJ/(kg·K)——
        # 不把 R 换成 kJ 的话，熵会算出 −1000 这种量级，整张 T-s 图是错的
        ds = cp * math.log(T[i] / T[i - 1]) - (gases.R / 1000.0) * math.log(p[i] / p[i - 1])
        s.append(s[-1] + ds)
    return [k for k, _ in seq], T, p, s


def fig01_ts(design=None):
    d = design or turbofan.design_point()
    keys, T, p, s = _stations_ts(d["站位"])

    fig, ax = new(7.2, 4.8)
    ax.plot(s, T, "-o", ms=4, lw=1.8, color=C[0], zorder=3)
    for i, k in enumerate(keys):
        # 相邻站点的温度只差几 K 时会叠在一起，左右交替标
        dx, dy = (6, 6) if i % 2 == 0 else (-22, 8)
        ax.annotate(k, (s[i], T[i]), textcoords="offset points",
                    xytext=(dx, dy), fontsize=9, color=C[0])
    ax.set_xlabel("熵增 s [kJ/(kg·K)]")
    ax.set_ylabel("总温 T* [K]")
    c1 = d["输入"]
    ax.set_title(f"图1 涡扇设计点 T-s 图（B={c1['B']:.2f}, "
                 f"OPR={d['性能']['总增压比']:.0f}, T45={c1['T45']:.0f} K）")
    ax.annotate("燃烧室：等压加热，熵增最大", xy=(s[4], T[4]),
                xytext=(-120, -30), textcoords="offset points", fontsize=9,
                arrowprops=dict(arrowstyle="->", lw=0.8, color=C[1]), color=C[1])
    return save(fig, "fig01_Ts图.png")


def fig02_stations(design=None):
    d = design or turbofan.design_point()
    st = d["站位"]
    keys = ["2", "22", "3", "4", "45", "4a", "5", "4c", "6"]
    # 完整站位名太长（「高压涡轮导向器后（掺混冷却气）」这种），
    # rotation=30 时相邻两个会叠在一起。用站位号 + 一个短名，号本身就在正文里出现过。
    short = {"2": "进气道出口", "22": "风扇出口", "3": "增压级出口", "4": "HPC 出口",
             "45": "燃烧室出口", "4a": "HPT 导向器后", "5": "HPT 出口",
             "4c": "LPT 进口", "6": "LPT 出口"}
    labels = [k + "\n" + short.get(k, "") for k in keys]
    T = [st[k]["T*"] for k in keys]
    p = [st[k]["p*"] / 1000.0 for k in keys]

    fig, ax1 = new(8.4, 4.6)
    x = np.arange(len(keys))
    ax1.bar(x, T, color=C[0], alpha=0.75, label="总温 T* [K]")
    ax1.set_ylabel("总温 T* [K]", color=C[0])
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=0, fontsize=8)

    ax2 = ax1.twinx()
    ax2.plot(x, p, "-s", color=C[1], lw=1.8, ms=5, label="总压 p* [kPa]")
    ax2.set_ylabel("总压 p* [kPa]", color=C[1])
    ax2.grid(False)
    ax1.set_title("图2 沿程总温/总压分布（内涵流道）")
    return save(fig, "fig02_站位分布.png")


def fig03_golden():
    """涡喷 golden case：本码 vs 教材，逐项偏差"""
    from engine import turbojet
    r = turbojet.design_point()
    items = [("F [N]", r["性能"]["F"], 36495.0, 1.0),
             ("Fs [N·s/kg]", r["性能"]["Fs"], 561.5, 1.0),
             ("sfc×1000", r["性能"]["sfc"] * 1000, 102.8, 1000.0),
             ("V5 [m/s]", r["站位"]["V5"], 542.6, 1.0)]
    names = [i[0] for i in items]
    dev = [(i[1] - i[2]) / i[2] * 100 for i in items]

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.6, 4.0))
    yy = np.arange(len(names))
    # 原版把 F(36500)、Fs(560)、sfc×1000(103)、V5(543) 直接画在同一根 x 轴上，
    # 结果后面三根柱子被压成看不见的细线——量纲差 70 倍，同轴一定废掉。
    # 改成「相对教材的比值」，5 个指标就都落在 1.000 附近，一眼能看出谁偏了多少。
    ratio = [i[1] / i[2] for i in items]
    a1.barh(yy, [1.0] * len(yy), 0.55, label="教材 = 1.000", color="#cccccc")
    a1.barh(yy, ratio, 0.55, label="本码 / 教材", color=C[0], alpha=0.9)
    for i, (rv, it) in enumerate(zip(ratio, items)):
        a1.annotate(f"{rv:.5f}", (rv, i), textcoords="offset points",
                    xytext=(4, -3), fontsize=8,
                    color="k", va="center")
    a1.axvline(1.0, color="k", lw=0.8, ls="--")
    a1.set_xlim(0.0, 1.35)
    a1.set_yticks(yy)
    a1.set_yticklabels(names, fontsize=9)
    a1.set_xlabel("本码值 / 教材值")
    a1.set_title("图3a 教材 11.2 算例复现（比值，1.000 为完全一致）")
    a1.legend(fontsize=8, loc="lower right")

    a2.barh(yy, dev, color=[C[2] if abs(d) < 0.5 else C[1] for d in dev])
    for i, dv in enumerate(dev):
        a2.annotate(f"{dv:+.2f}%", (dv, i), textcoords="offset points",
                    xytext=(4, -3), fontsize=9)
    a2.set_yticks(yy)
    a2.set_yticklabels([n.split()[0] for n in names], fontsize=9)
    a2.axvline(0, color="k", lw=0.8)
    a2.set_xlabel("相对教材偏差 [%]")
    a2.set_title("图3b 偏差均 <0.3%（教材圆整 T2* 所致）")
    return save(fig, "fig03_golden验证.png")


def fig04_bleed_ratio(rows=None):
    rows = rows or sensitivity.sweep_B()
    x = [r["B设定"] for r in rows]
    fig, ax1 = new(7.2, 4.4)
    ax1.plot(x, [r["sfc"] for r in rows], "-o", color=C[0], lw=2, label="sfc")
    ax1.set_xlabel("涵道比 B")
    ax1.set_ylabel("耗油率 sfc [kg/(N·h)]", color=C[0])
    ax2 = ax1.twinx()
    ax2.plot(x, [r["Fs"] for r in rows], "-s", color=C[1], lw=1.8, label="Fs")
    ax2.set_ylabel("单位推力 Fs [N·s/kg]", color=C[1])
    ax2.grid(False)
    b_dp = turbofan.design_point()["输入"]["B"]
    ax1.axvline(b_dp, ls="--", color=C[2], lw=1.2)
    # 之前用 rows[0] 的 y 值当锚点：那是 B 最小的那个点，sfc 最高，
    # 于是标注被顶到图顶端、压在标题上。改成贴竖线中段。
    y_lo, y_hi = ax1.get_ylim()
    ax1.annotate("设计点 B={:.2f}".format(b_dp),
                 xy=(b_dp, y_lo + 0.04 * (y_hi - y_lo)),
                 fontsize=9, color=C[2], xytext=(8, 0), textcoords="offset points",
                 va="bottom")
    ax1.set_title("图4 涵道比对耗油率与单位推力（单调改善、收益递减）")
    return save(fig, "fig04_涵道比影响.png")


def fig05_t45(rows=None):
    rows = rows or sensitivity.sweep_T45()
    x = [r["T45"] for r in rows]
    fig, ax1 = new(7.2, 4.4)
    ax1.plot(x, [r["F"] / 1000.0 for r in rows], "-o", color=C[0], lw=2)
    ax1.set_xlabel("涡轮前温度 T4.5* [K]")
    ax1.set_ylabel("推力 F [kN]", color=C[0])
    ax2 = ax1.twinx()
    ax2.plot(x, [r["sfc"] for r in rows], "-s", color=C[1], lw=1.8)
    ax2.set_ylabel("sfc [kg/(N·h)]", color=C[1])
    ax2.grid(False)
    annotate_extreme(ax2, x, [r["sfc"] for r in rows], "sfc 极小")
    t_dp = turbofan.design_point()["输入"]["T45"]
    ax1.axvline(t_dp, ls="--", color=C[2], lw=1.2)
    ax1.annotate(f"设计点 {t_dp:.0f} K", xy=(t_dp, rows[0]["F"] / 1000.0), fontsize=9,
                 color=C[2], xytext=(6, 12), textcoords="offset points")
    i_min = min(range(len(rows)), key=lambda k: rows[k]["sfc"])
    ax1.set_title(f"图5 涡轮前温度影响：sfc 在 {x[i_min]:.0f} K 取极小，"
                  f"设计点 {t_dp:.0f} K 偏热")
    return save(fig, "fig05_涡轮前温度.png")


def fig06_pressure_map():
    fans, oprs, g = sensitivity.sweep_pressure_ratio()
    G = np.array(g, dtype=float)
    fig, ax = new(7.4, 5.2)
    X, Y = np.meshgrid(fans, oprs)
    cs = ax.contourf(X, Y, G, levels=32, cmap="viridis", extend="both")
    cl = ax.contour(X, Y, G, levels=12, colors="white", linewidths=0.55, alpha=0.85)
    ax.clabel(cl, inline=True, fontsize=8, fmt="%.4f")
    fig.colorbar(cs, ax=ax, label="sfc [kg/(N·h)]")
    d6 = turbofan.design_point()
    pf, op = d6["输入"]["pi_fan"], d6["性能"]["总增压比"]
    ax.plot([pf], [op], "o", ms=9, mfc="none", mec=C[1], mew=2)
    ax.annotate(f"设计点\n({pf:.2f}, {op:.0f})", xy=(pf, op), xytext=(12, -6),
                textcoords="offset points", color=C[1], fontsize=9)
    ax.set_xlabel("风扇增压比 π_fan")
    ax.set_ylabel("总增压比 OPR")
    ax.set_title("图6 风扇压比 × 总压比 → 耗油率（最优点在网格边界外）")
    return save(fig, "fig06_压比热力图.png")


def fig07_eff(rows=None):
    rows = rows or sensitivity.sweep_efficiency()
    # 每个部件 ±3% 各一行，名称本身重复；不标方向会出现两个「低压涡轮效率」
    names = [f"{r['名称']} {r['变化%']:+.0f}%" for r in rows]
    dsfc = [r["Δsfc%"] for r in rows]
    fig, ax = new(7.2, 4.2)
    yy = np.arange(len(names))
    cols = [C[1] if v > 0 else C[2] for v in dsfc]
    ax.barh(yy, dsfc, color=cols)
    span = max(abs(v) for v in dsfc) or 1.0
    for i, v in enumerate(dsfc):
        ax.annotate(f"{v:+.2f}%", (v, i), textcoords="offset points",
                    xytext=(6, -3) if v > 0 else (-8, -3),
                    ha="left" if v > 0 else "right", fontsize=9)
    ax.set_yticks(yy)
    ax.set_yticklabels(names, fontsize=9)
    ax.axvline(0, color="k", lw=0.8)
    ax.set_xlim(-span * 1.28, span * 1.28)
    ax.set_xlabel("sfc 变化 [%]")
    ax.set_title("图7 部件效率 ±3% 的耗油率敏感度排序")
    return save(fig, "fig07_效率敏感度.png")


def fig08_bleed(rows=None):
    rows = rows or sensitivity.sweep_bleed()
    x = [r["总引气"] for r in rows]
    fig, ax1 = new(7.2, 4.4)
    ax1.plot(x, [r["dF_%"] for r in rows], "-o", color=C[0], lw=2)
    ax1.set_xlabel("冷却引气占总空气流量比例")
    ax1.set_ylabel("推力变化 ΔF [%]", color=C[0])
    ax1.axhline(0, color="k", lw=0.8)
    ax2 = ax1.twinx()
    ax2.plot(x, [r["T45_need"] for r in rows], "-s", color=C[1], lw=1.8)
    ax2.set_ylabel("维持推力所需 T45* [K]", color=C[1])
    ax2.grid(False)
    ax1.axvline(0.16, ls="--", color=C[2], lw=1.2)
    ax1.set_title("图8 引气的真实代价：每 4% 引气 = 丢 2~3% 推力或抬高 40~50 K")
    return save(fig, "fig08_引气代价.png")


def _curve2(rows, xk, y1k, xlabel, title, name, c1=C[0], c2=C[1]):
    x = [r[xk] for r in rows]
    # 数据统一是 N（sensitivity 里不再预先除以 1000），画图时才换 kN
    y1 = [r[y1k] / 1000.0 for r in rows]
    fig, ax1 = new(7.2, 4.4)
    ax1.plot(x, y1, "-o", color=c1, lw=2)
    # matplotlib 的自动刻度在「数据最小值离整刻度很近」时会插一个半截刻度，
    # 图9 上就出现过 130、140 并列（间距 10）而后面的刻度间距 20 —— 看着像轴坏了。
    # 强制成整步长，两张特性图的刻度就都规整了。
    from matplotlib.ticker import MultipleLocator
    import math as _m
    # 刻度步长固定成整十/整二十，且上下各留一格，避免数据点顶在图框边缘
    _rng = max(y1) - min(y1)
    _step = 20.0 if _rng > 60 else (10.0 if _rng > 25 else 5.0)
    _lo = _m.floor(min(y1) / _step) * _step - _step * 0.35
    _hi = _m.ceil(max(y1) / _step) * _step + _step * 0.25
    ax1.set_ylim(_lo, _hi)
    ax1.yaxis.set_major_locator(MultipleLocator(_step))
    ax1.set_xlabel(xlabel)
    ax1.set_ylabel(f"推力 {y1k} [kN]", color=c1)
    ax2 = ax1.twinx()
    sfc = [r["sfc"] for r in rows]
    ax2.plot(x, sfc, "-s", color=c2, lw=1.8)
    ax2.set_ylabel("sfc [kg/(N·h)]", color=c2)
    ax2.grid(False)
    bad = [i for i, s in enumerate(sfc) if s != s]
    if bad:
        ax1.axvspan(x[bad[0]] - 0.02, x[-1], color="0.85", alpha=0.6)
        ax1.annotate("超出模型适用\n范围（无解）", xy=(x[bad[0]], y1[bad[0]]),
                     xytext=(-72, 0), textcoords="offset points",
                     fontsize=9, color=C[1])
    ax1.set_title(title)
    return save(fig, name)


def fig09_mach(rows=None):
    rows = rows or sensitivity.sweep_Ma()
    c = turbofan.design_point()["输入"]
    return _curve2(rows, "Ma", "F", "马赫数 Ma",
                   f"图9 速度特性（H={c['H']:.2f} km，T45={c['T45']:.0f} K 固定）",
                   "fig09_速度特性.png")


def fig10_alt(rows=None):
    rows = rows or sensitivity.sweep_H()
    c = turbofan.design_point()["输入"]
    return _curve2(rows, "H", "F", "飞行高度 H [km]",
                   f"图10 高度特性（Ma={c['Ma0']:.2f}，T45={c['T45']:.0f} K 固定）",
                   "fig10_高度特性.png")


ALL_CORE = [fig01_ts, fig02_stations, fig03_golden, fig04_bleed_ratio, fig05_t45,
            fig06_pressure_map, fig07_eff, fig08_bleed, fig09_mach, fig10_alt]

if __name__ == "__main__":
    for fn in ALL_CORE:
        print("  生成", fn())
