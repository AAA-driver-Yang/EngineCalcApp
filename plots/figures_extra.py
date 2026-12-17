"""图 11-20：特性线、包线、效率分解、对比与敏感度总览"""

import matplotlib.pyplot as plt
import numpy as np

from engine import sensitivity, turbofan
from plots import style
from plots.style import C, new, save


def _throttle_rows(t45_list=None):
    """节流特性采样点

    下限停在 1500 K。引进部件特性线之后，涡轮前温度再往下压，核心流量被
    导向器壅塞锁死而风扇还在按自己的堵塞线转，算出来的涵道比会突破设计值的
    两倍，模型里「风扇始终在堵塞线上」这个假设已经不成立，求解器会拒绝收敛。
    这是模型的适用边界，不是数值问题——所以节流曲线只画到 1500 K，
    并在报告里说明下限的来历，而不是硬把点画上去。
    """
    d = turbofan.design_point()
    c = d["输入"]
    if t45_list is None:
        # 起点跟着设计点的 T45 走，下面按 25 K 递减，最低停在 1500 K
        t0 = c["T45"]
        t45_list = [t0] + [t0 - 25.0 * k for k in range(1, 13) if t0 - 25.0 * k >= 1500.0]
    from engine import offdesign
    out = []
    for t in t45_list:
        r = offdesign.solve(d, c["H"], c["Ma0"], t)
        out.append({"T45": t, "F": r["性能"]["F"] / 1000.0,
                    "sfc": r["性能"]["sfc"], "B": r["性能"]["涵道比"],
                    "N_LP": r["解"]["N̄_LP"], "N_HP": r["解"]["N̄_HP"],
                    "f": r["性能"]["f"]})
    return out


def fig11_throttle(rows=None):
    rows = rows or _throttle_rows()
    x = [r["T45"] for r in rows]
    fig, ax1 = new(7.2, 4.4)
    ax1.plot(x, [r["F"] for r in rows], "-o", color=C[0], lw=2)
    ax1.set_xlabel("涡轮前温度 T4.5* [K]（相当于油门）")
    ax1.set_ylabel("推力 F [kN]", color=C[0])
    ax2 = ax1.twinx()
    ax2.plot(x, [r["sfc"] for r in rows], "-s", color=C[1], lw=1.8)
    ax2.set_ylabel("sfc [kg/(N·h)]", color=C[1])
    ax2.grid(False)
    ax1.set_title("图11 节流特性：推力近线性下降，sfc 先降后升")
    return save(fig, "fig11_节流特性.png")


def fig12_speed(rows=None):
    rows = rows or _throttle_rows()
    x = [r["T45"] for r in rows]
    fig, ax = new(7.2, 4.2)
    ax.plot(x, [r["N_LP"] for r in rows], "-o", color=C[0], lw=2, label="低压转子 N*_LP")
    ax.plot(x, [r["N_HP"] for r in rows], "-s", color=C[1], lw=2, label="高压转子 N*_HP")
    ax.set_xlabel("涡轮前温度 T4.5* [K]")
    ax.set_ylabel("相似转速 N*")
    ax.legend()
    ax.set_title("图12 双轴转速随油门：高压转子明显更「倔」")
    return save(fig, "fig12_转速特性.png")


def fig13_b_bypass(rows=None):
    rows = rows or _throttle_rows()
    x = [r["T45"] for r in rows]
    fig, ax = new(7.2, 4.2)
    ax.plot(x, [r["B"] for r in rows], "-o", color=C[3], lw=2)
    ax.set_xlabel("涡轮前温度 T4.5* [K]")
    ax.set_ylabel("实际涵道比 B")
    ax.set_title("图13 降油门时涵道比反而上升：核心被导向器壅塞锁死，外涵仍在转")
    return save(fig, "fig13_涵道比随油门.png")


def fig14_compressor_map():
    """本模型用的部件特性线（不是幂律！）

    图上一开始画的是 π = π_d·N^m 的幂律，那是引进 components.py 之前的老模型。
    现在的压比由工作线关系 π = 1 + (π_d−1)·ψ(N̄)·N̄² 给出，
    ψ(N̄) = 1 − k(1−N̄)²。图画错会直接和正文的式(5-1)矛盾，所以按实际实现重画。
    """
    from engine import components as cp

    xs = np.linspace(0.70, 1.15, 90)
    fig, axes = plt.subplots(1, 3, figsize=(11.2, 3.9))

    # (a) 压比随换算转速
    for k, lab, pr_d, col in ((cp.K_FAN, "风扇/增压级 k=0.62", 1.70, C[0]),
                              (cp.K_HPC, "高压压气机 k=0.80", 14.53, C[1])):
        # 必须归一化：风扇 π_d=1.70、HPC π_d=14.53，直接画绝对压比差 8 倍，
        # 图上只能看到两条互不相干的曲线，k 的影响完全看不出来。
        ys = [cp.pr_from_speed(pr_d, x, k) / pr_d for x in xs]
        axes[0].plot(xs, ys, lw=2, color=col, label=lab)
    axes[0].axvline(1.0, ls=":", color="k", lw=0.9)
    axes[0].set_xlabel("换算转速 N*")
    axes[0].set_ylabel("归一化增压比 π / π_d")
    axes[0].set_title("(a) 压比-转速")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)

    # (b) 流量系数与效率
    axes[1].plot(xs, [cp.flow_frac(x) for x in xs], lw=2, color=C[2], label="流量系数")
    axes[1].plot(xs, [cp.eta_ratio(x) for x in xs], lw=2, color=C[3], label="效率比 η/η_d")
    axes[1].axvline(1.0, ls=":", color="k", lw=0.9)
    axes[1].set_xlabel("换算转速 N*")
    axes[1].set_ylim(0.5, 1.05)
    axes[1].set_title("(b) 流量与效率")
    axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.3)

    # (c) 等转速线上压比随流量系数的走向（工作线族）
    for k, lab, col in ((cp.K_FAN, "风扇 k=0.62", C[0]), (cp.K_HPC, "HPC k=0.80", C[1])):
        pairs = []
        for nc in (0.80, 0.90, 1.00, 1.10):
            pr_d = 1.70 if k == cp.K_FAN else 14.53
            pairs.append((cp.flow_frac(nc), 1.0 + (pr_d - 1.0) * cp.psi_ratio(nc, k) * nc ** 2))
        xs2 = [t[0] for t in pairs]
        ys2 = [t[1] for t in pairs]
        axes[2].plot(xs2, ys2, "o-", lw=1.8, ms=4, color=col, label=lab)
    axes[2].set_xlabel("流量系数")
    axes[2].set_ylabel("增压比 π")
    axes[2].set_yscale("log")
    axes[2].set_title("(c) 转速线族")
    axes[2].legend(fontsize=8)
    axes[2].grid(alpha=0.3)

    fig.suptitle("图14 本模型采用的部件特性线（换算转速驱动，非幂律近似）", fontsize=12)
    fig.tight_layout()
    return save(fig, "fig14_幂律特性线.png")


def _grid2d(xkey, xs, ykey, ys):
    """按 (xkey, ykey) 做二维设计点扫描，返回 G[行=y][列=x]

    两个键名都必须是 turbofan.DEFAULT 里真实存在的（"B"、"T45"...）。
    写成 "b_d" 这种内部锚点名不会报错，只会被静默忽略——
    整张图每格都算成同一个设计点，看上去像「这个参数没影响」。
    算不出来的格点填 NaN，由调用方涂灰，不许填 0。
    """
    G = []
    for y in ys:
        row = []
        for x in xs:
            try:
                r = turbofan.design_point({xkey: x, ykey: y})
                row.append(r["性能"]["sfc"])
            except Exception:
                row.append(float("nan"))
        G.append(row)
    return G


def fig15_b_t45():
    """涵道比 × 涡轮前温度 → 耗油率

    两条必须钉住的规矩：
    1. 配置键是 "B"，不是 "b_d"。写成 "b_d" 的话 design_point 根本读不到，
       整张图每个格点都返回同一个设计点，看上去「全图一个颜色 + 一条等值线」，
       极容易被误判成「物理上没差别」。
    2. 设计点标记必须从 design_point() 现取，不能写死 6.68/1801——
       参数一改，环就落在错的地方。
    """
    # 网格必须以设计点为中心铺开。写死 4~8 的话，用户把 B 改到 3，
    # 设计点直接落在图外（圆圈飘在空白区里），低于 4 的整片也算不出来。
    d = turbofan.design_point()
    b_dp, t_dp = d["输入"]["B"], d["输入"]["T45"]
    b_lo, b_hi = max(0.0, b_dp - 3.0), b_dp + 3.0
    xs = [round(b_lo + (b_hi - b_lo) * i / 10.0, 3) for i in range(11)]
    ys = [round(t_dp - 250 + i * 50) for i in range(11)]
    G = _grid2d("B", xs, "T45", ys)

    fig, ax = new(7.4, 4.8)
    import matplotlib as mpl
    cmap = mpl.colormaps["plasma"].copy()
    cmap.set_bad("#3a3a3a")          # 无解格点涂深灰，别留白
    Gm = np.ma.masked_invalid(G)
    X, Y = np.meshgrid(xs, ys)
    # 色阶取实际数据范围，避免被个别异常点把下限拉到 0
    vmin, vmax = float(np.nanmin(G)), float(np.nanmax(G))
    cs = ax.contourf(X, Y, Gm, levels=32, cmap=cmap, extend="both")
    if np.isfinite(G).sum() > 3:
        cl = ax.contour(X, Y, Gm, levels=np.linspace(vmin, vmax, 10),
                        colors="white", linewidths=0.6, alpha=0.85)
        ax.clabel(cl, inline=True, fontsize=7, fmt="%.4f")
    fig.colorbar(cs, ax=ax, label="sfc [kg/(N·h)]")
    ax.plot([b_dp], [t_dp], "o", ms=10, mfc="none", mec="cyan", mew=2,
            label=f"设计点 (B={b_dp:.2f}, T45={t_dp:.0f} K)")
    ax.legend(fontsize=8, loc="upper right")
    ax.set_xlabel("涵道比 B")
    ax.set_ylabel("涡轮前温度 T45* [K]")
    ax.set_title("图15 涵道比 × 涡轮前温度 → 耗油率")
    return save(fig, "fig15_B-T45热力图.png")


def _solve_with_derate(d, h, ma, t45, t_floor=900.0, iters=9, x0=None):
    """算不出来的工况，找「这个工况下能维持的最大涡轮前温度」

    为什么必须降温：本模型是「固定几何 + 给定涡轮前温度」。低空慢速时外涵喷口
    落压比不足，固定面积下方程组无解。这不是数值不收敛，是这套模型在该工况不自洽。

    参考 JetForge：边界不该当成「失败」，而该当成「切换工作模式」。
    真实发动机此时转速调节器把燃油量收回来，并明确告诉你「是哪个限值卡住了」。
    这里对应的就是：T45 被压到最大可行值。

    性能上有一处必须小心：直接对无解工况二分 9 次，等于 9×25 次 Newton 重搜，
    单独一张包线图会从 15 s 涨到 190 s（589 个点里有 118 个无解）。
    所以先打三根探针（低温 / 中段 / 偏高）粗定位可行区间，找到再二分。

    返回 (结果, 实际T45)；整段区间都无解则返回 (None, None)。
    """
    from engine import offdesign
    try:
        return offdesign.solve(d, h, ma, t45, x0=x0), t45
    except Exception:
        pass

    # 注意：低温解不出来**不等于**整段都解不出来。可行区间可能是中间一段
    # （温度太低涡轮拿不出功，风扇被拖到无解区），所以探针要从低扫到高。
    span = t45 - t_floor
    best = None
    lo = None
    for frac in (0.0, 0.5, 0.8, 0.95):
        tp = t_floor + frac * span
        try:
            r = offdesign.solve(d, h, ma, tp, x0=x0)
            best, lo = (r, tp), tp
            break
        except Exception:
            continue
    if lo is None:
        return None, None

    hi = t45
    for _ in range(iters):
        if hi - lo < 2.0:
            break
        mid = 0.5 * (lo + hi)
        try:
            r = offdesign.solve(d, h, ma, mid, x0=x0)
            best, lo = (r, mid), mid
        except Exception:
            hi = mid
    return best


# 包线扫描的网格：**必须等间距**
# 之前用的是 [0, 0.2, 0.3, ...] 这种手挑的点，contourf 会把 0→0.2 那段
# 拉成两倍宽，图上看起来像坐标系画错了。等间距网格才能让色块规整。
_MA = [round(0.05 * i, 2) for i in range(19)]        # 0.00 ~ 0.90，步长 0.05
_H = [round(0.5 * i, 1) for i in range(31)]          # 0.0 ~ 15.0 km，步长 0.5


def _envelope(metric, t45=None, label=""):
    """扫 Ma × H 全包线，返回 (mas, hs, 指标矩阵, 降额矩阵)

    metric: "F"（推力 kN）或 "Fs"（单位推力 N·s/kg）
    """
    d = turbofan.design_point()
    c = d["输入"]
    t_design = c["T45"] if t45 is None else t45
    G = np.full((len(_H), len(_MA)), np.nan)
    T = np.full((len(_H), len(_MA)), np.nan)
    # 热启动：包线网格是连续扫的，相邻点解挨得很近，拿上一次的成功解当起点
    # 比每次从设计点重新搜快一个量级——之前整张图要跑好几分钟。
    x0 = None
    for j, h in enumerate(_H):
        for i, ma in enumerate(_MA):
            r, t = _solve_with_derate(d, h, ma, t_design, x0=x0)
            if r is not None:
                x0 = [r["解"]["N̄_LP"], r["解"]["N̄_HP"], r["解"]["B"]]
                G[j, i] = r["性能"][metric] / (1000.0 if metric == "F" else 1.0)
                T[j, i] = t
    return list(_MA), list(_H), G, T, t_design


def _envelope_plot(metric, fname, unit, title, t45=None, fmt="%.0f", levels=32):
    """通用的「Ma × H 二维热力图」，推力图和单位推力图共用一套画法"""
    import matplotlib as mpl
    mas, hs, G, T, t_design = _envelope(metric, t45)
    fig, ax = new(7.6, 5.2)
    cmap = style.heat_cmap()
    Gm = np.ma.masked_invalid(G)
    X, Y = np.meshgrid(mas, hs)
    ax.set_facecolor("#d9d9d9")
    cs = ax.contourf(X, Y, Gm, levels=levels, cmap=cmap, extend="both")
    cl = ax.contour(X, Y, Gm, levels=12, colors="k", linewidths=0.55, alpha=0.5)
    ax.clabel(cl, inline=True, fontsize=7, fmt=fmt)
    cb = fig.colorbar(cs, ax=ax)
    cb.set_label(f"{metric == 'F' and '推力 F' or '单位推力 F_s'} [{unit}]")
    derated = T < t_design - 1.0
    if derated.any():
        ax.contour(X, Y, derated.astype(float), levels=[0.5], colors="k",
                   linewidths=1.4, linestyles="--")
    dp = turbofan.design_point()["输入"]
    ax.plot([dp["Ma0"]], [dp["H"]], "*", ms=16, color="k",
            label=f"设计点 (Ma0={dp['Ma0']:.2f}, H={dp['H']:.2f} km)")
    h_, l_ = ax.get_legend_handles_labels()
    if derated.any():
        h_.append(mpl.lines.Line2D([], [], color="k", ls="--", lw=1.4))
        l_.append("降额运行区（T45 被压到可行上限）")
    h_.append(mpl.patches.Patch(color="#d9d9d9"))
    l_.append("无解（固定几何模型超出适用范围）")
    # 图例放右下角外侧：左下角正好是无解灰区 + 低推力白区，压上去看不清
    # 图例放图下方外侧：左下角正好是无解灰区 + 低推力白区，压上去看不清；
    # 放右侧又会跟 colorbar 打架。
    ax.legend(h_, l_, fontsize=7.5, loc="upper center",
              bbox_to_anchor=(0.5, -0.13), ncol=3, frameon=False)
    ax.set_xlabel("马赫数 Ma")
    ax.set_ylabel("飞行高度 H [km]")
    ax.set_title(title)
    return save(fig, fname)


def fig16_envelope():
    """图16 推力 × 高度 × 马赫 热力图"""
    return _envelope_plot(
        "F", "fig16_包线热力图.png", "kN",
        "图16 飞行包线内推力分布（推力 F，固定几何）", levels=14)


def fig16b_specific_thrust():
    """图16b 单位推力 × 高度 × 马赫 热力图"""
    return _envelope_plot(
        "Fs", "fig16b_单位推力热力图.png", "N·s/kg",
        "图16b 飞行包线内单位推力分布（固定几何）", levels=14)


def fig22_throttle():
    """图22 不同节流阀下的推力特性：每条曲线对应一个涡轮前温度"""
    d = turbofan.design_point()
    c = d["输入"]
    # 五个油门档位，全部相对当前设计点的 T45 排下来。再低就算不出来了——
    # 内涵喷口总压会低于环境背压，那是真实的熄火边界，不是数值问题。
    t_dp = c["T45"]
    gears = [(t_dp, f"设计点 {t_dp:.0f} K")] + [
        (t_dp - dt, f"{t_dp - dt:.0f} K") for dt in (81, 161, 241, 321)]
    gears[-1] = (gears[-1][0], f"{gears[-1][0]:.0f} K（慢车）")
    fig, axes = plt.subplots(1, 2, figsize=(11.4, 4.6))

    # 左：固定设计点高度，推力随马赫数
    for k, (t45, lab) in enumerate(gears):
        xs, ys = [], []
        for ma in [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.85]:
            r, _t = _solve_with_derate(d, c["H"], ma, t45)
            if r is not None:
                xs.append(ma)
                ys.append(r["性能"]["F"] / 1000.0)
        if xs:
            axes[0].plot(xs, ys, "o-", ms=4, lw=1.6, color=style.C[k % 7], label=lab)
    axes[0].set_xlabel("马赫数 Ma")
    axes[0].set_ylabel("推力 F [kN]")
    axes[0].set_title(f"H = {c['H']:.2f} km 时的速度特性")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)

    # 右：固定 Ma=0.8，推力随高度
    for k, (t45, lab) in enumerate(gears):
        xs, ys = [], []
        hs = sorted({0, 3, 6, 9, round(c["H"], 1), 13})
        for h in hs:
            r, _t = _solve_with_derate(d, h, c["Ma0"], t45)
            if r is not None:
                xs.append(h)
                ys.append(r["性能"]["F"] / 1000.0)
        if xs:
            axes[1].plot(xs, ys, "s-", ms=4, lw=1.6, color=style.C[k % 7], label=lab)
    axes[1].set_xlabel("飞行高度 H [km]")
    axes[1].set_ylabel("推力 F [kN]")
    axes[1].set_title("Ma = 0.80 时的高度特性")
    axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.3)

    fig.suptitle("图22 不同节流阀开度下的推力特性（节流阀以涡轮前温度表征）", fontsize=12)
    fig.tight_layout()
    return save(fig, "fig22_节流特性.png")


def fig17_thrust_split(rows=None):
    rows = rows or sensitivity.sweep_B()
    x = [r["B设定"] for r in rows]
    d = turbofan.design_point()
    # 用推力比随 B 的变化近似分解（内涵份额 = 1/(1+比)）
    fig, ax = new(7.2, 4.3)
    ratio = [r.get("涵道推力比", float("nan")) for r in rows]
    ax.plot(x, ratio, "-o", color=C[4], lw=2)
    ax.set_xlabel("涵道比 B")
    ax.set_ylabel("外涵推力 / 内涵推力")
    ax.set_title("图17 推力按流道分解：涵道比越大，外涵贡献越主导")
    return save(fig, "fig17_推力分解.png")


def fig18_fs_sfc():
    """单位推力–耗油率权衡（帕累托前沿）"""
    fans = [1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 2.0]
    oprs = [24, 30, 36, 42, 48]
    fig, ax = new(7.2, 4.8)
    for k, opr in enumerate(oprs):
        pts = []
        for f in fans:
            try:
                r = turbofan.design_point({"pi_fan": f,
                                           "pi_hpc": opr / (f * turbofan.design_point()["输入"]["pi_bp"])})
                pts.append((r["性能"]["Fs_总"], r["性能"]["sfc"]))
            except Exception:
                continue
        if pts:
            xs, ys = zip(*pts)
            ax.plot(xs, ys, "-o", ms=4, lw=1.6,
                    color=C[k % len(C)], label=f"OPR={opr}")
    ax.set_xlabel("单位推力 Fs（按总流量）[N·s/kg]")
    ax.set_ylabel("sfc [kg/(N·h)]")
    ax.legend(fontsize=8, ncol=2)
    ax.set_title("图18 单位推力–耗油率权衡：沿每条线向右是加大风扇压比")
    return save(fig, "fig18_权衡曲线.png")


def fig19_compare():
    """涡喷 vs 涡扇：同口径对比"""
    from engine import turbojet
    b = turbofan.design_point()
    config = b["输入"]
    a = turbojet.design_point({
        "H": config["H"], "Ma0": config["Ma0"], "T3": config["T45"],
        "qm": config["qm"], "sigma_in": config["sigma_in"],
    })
    items = [("单位推力 [N·s/kg]", a["性能"]["Fs"], b["性能"]["Fs_总"]),
             ("耗油率 [kg/(N·h)]", a["性能"]["sfc"], b["性能"]["sfc"]),
             ("总增压比 [-]", a["输入"]["pi_c"], b["性能"]["总增压比"])]
    fig, axes = plt.subplots(1, 3, figsize=(10.4, 4.0))
    for k, (name, v1, v2) in enumerate(items):
        ax = axes[k]
        ax.bar([0, 1], [v1, v2], color=["#888888", C[0]], width=0.6)
        for i, v in enumerate((v1, v2)):
            ax.annotate(f"{v:.4g}", (i, v), ha="center",
                        textcoords="offset points", xytext=(0, 4), fontsize=10)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["涡喷", "涡扇"], fontsize=9)
        ax.set_title(name, fontsize=10)
        ax.set_ylim(0, max(v1, v2) * 1.22)
    fig.suptitle(f"涡喷与涡扇对比（H = {config['H']:.2f} km，"
                 f"Ma = {config['Ma0']:.2f}，燃烧室出口 {config['T45']:.0f} K）", fontsize=12)
    fig.tight_layout()
    return save(fig, "fig19_涡喷涡扇对比.png")


def fig20_tornado():
    """把所有敏感度归一到一个坐标，按影响大小排序"""
    rows = sensitivity.sweep_efficiency()
    # 每个部件扰动 ±3% 各一行，名称完全一样；不标注方向的话，y 轴会出现
    # 两个「低压涡轮效率」，读者无从判断哪根是效率提高、哪根是降低。
    data = [(f"{r['名称']}  {r['变化%']:+.0f}%", abs(r["Δsfc%"])) for r in rows]
    data.sort(key=lambda t: t[1])
    names = [d[0] for d in data]
    vals = [d[1] for d in data]

    fig, ax = new(7.4, 4.2)
    yy = np.arange(len(names))
    ax.barh(yy, vals, color=C[0], alpha=0.85)
    for i, v in enumerate(vals):
        ax.annotate(f"{v:.2f}%", (v, i), textcoords="offset points",
                    xytext=(5, -3), fontsize=9)
    ax.set_yticks(yy)
    ax.set_yticklabels(names, fontsize=9)
    ax.set_xlabel("效率变化 3% 引起的 |Δsfc| [%]")
    ax.set_title("图20 敏感度总览：优化的钱应该花在哪里")
    return save(fig, "fig20_敏感度总览.png")


ALL_EXTRA = [fig11_throttle, fig12_speed, fig13_b_bypass, fig14_compressor_map,
             fig15_b_t45, fig16_envelope, fig17_thrust_split, fig18_fs_sfc,
             fig19_compare, fig20_tornado]

if __name__ == "__main__":
    for fn in ALL_EXTRA:
        print("  生成", fn())

def fig21_exhaust_mode():
    """图21 分开排气 vs 混合排气：同一台发动机两种排气方案的定量对比"""
    from engine import mixing
    d = turbofan.design_point()
    st, nz, c = d["站位"], d["喷管"], d["输入"]
    fl = d["来流"]
    qm_c = nz["内涵排气流量"]
    qm_b = nz["外涵排气流量"]
    m = mixing.best_mixed_thrust(qm_c, st["6"]["T*"], st["6"]["p*"],
                                 qm_b, st["13"]["T*"], st["13"]["p*"],
                                 fl["p0"], c["qm"] * (1.0 + c["B"]), fl["V0"])
    f_split = d["性能"]["F"]
    f_mix = m["F"]
    gain = f_mix / f_split - 1.0

    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.6),
                             gridspec_kw={"width_ratios": [1.0, 1.35]})

    ax = axes[0]
    bars = ax.bar([0, 1], [f_split / 1000, f_mix / 1000],
                  color=["#888888", C[0]], width=0.55)
    for i, v in enumerate((f_split / 1000, f_mix / 1000)):
        ax.annotate(f"{v:.2f} kN", (i, v), ha="center",
                    textcoords="offset points", xytext=(0, 5), fontsize=10)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["分开排气", "混合排气"], fontsize=10)
    ax.set_ylabel("总推力 F [kN]")
    ax.set_ylim(0, max(f_split, f_mix) / 1000 * 1.25)
    ax.set_title(f"推力对比：混合排气 {gain:+.1%}", fontsize=11)

    ax = axes[1]
    ax.axis("off")
    rows = [
        ["项目", "分开排气", "混合排气"],
        ["喷口数量", "2 个", "1 个"],
        ["总排气流量 kg/s", f"{qm_c + qm_b:.1f}", f"{m['混合']['qm_m']:.1f}"],
        ["混合室压力 Pa", "—", f"{m['混合']['p_m']:.0f}"],
        ["掺混后总压 Pa", "—", f"{m['混合']['p_m*']:.0f}"],
        ["出口速度 m/s", f"内涵 {nz['内涵']['V']:.0f} / 外涵 {nz['外涵']['V']:.0f}",
         f"{m['喷管']['V']:.0f}"],
        ["出口总面积 m^2", f"{nz['内涵喷口面积'] + nz['外涵喷口面积']:.3f}",
         f"{m['A_e']:.3f}"],
        ["总推力 kN", f"{f_split / 1000:.2f}", f"{f_mix / 1000:.2f}"],
        ["耗油率 kg/(N·h)", f"{d['性能']['sfc']:.4f}",
         f"{d['性能']['燃油流量'] * 3600 / f_mix:.4f}"],
    ]
    tb = ax.table(cellText=rows[1:], colLabels=rows[0], loc="center", cellLoc="center")
    tb.auto_set_font_size(False)
    tb.set_fontsize(9)
    tb.scale(1.0, 1.5)
    for j in range(3):
        tb[0, j].set_facecolor("#e8e8e8")
    ax.set_title("两种排气方案的关键参数", fontsize=11)

    fig.suptitle("图21 分开排气与混合排气的定量对比（同一设计点）", fontsize=12)
    fig.tight_layout()
    return save(fig, "fig21_排气方式对比.png")

