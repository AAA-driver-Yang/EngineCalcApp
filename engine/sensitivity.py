"""六项敏感性分析（课程标准 §3.5）

每组扫描的「口径」必须说清楚，否则数据一多就自己对不上：

    改 B / T45 / 压比 / 效率 / 引气 时，每一点都**重算一个完整设计点**
    —— 相当于每个参数组合都是一台重新定型的发动机，各自反算自己的喷口面积。
    这是敏感性分析的常规口径（比"只改一个数不重新定型"更贴近工程决策），
    但也意味着：不同点之间 F 的绝对差里，混着"流量随之变化"的成分。
    所以各组都同时给出「按总流量的单位推力」和「sfc」，后者才是可比量。

单位推力的定义（报告里要写死）：
    Fs = F / (qm_core·(1 + B))        ← 按总空气流量（涡扇就是这么定义的）
"""

from . import turbofan

# 基准配置（None 表示用 turbofan.DEFAULT）
def _cfg(cfg: dict | None = None) -> dict:
    """组装一份完整配置：DEFAULT → 界面登记的生效配置 → 本次显式参数

    这里原来漏了中间那层。sweep_* 拿到的是 DEFAULT 的 qm=100，再把它当成
    「显式 cfg」传给 design_point()，而显式参数优先级最高，于是 set_active_config()
    登记的值整个被盖掉——界面把流量改成 50，速度特性图还是按 100 画。
    design_point() 自己是对的，所以单点计算看不出问题，只有走 sweep 这条链才暴露。
    """
    c = dict(turbofan.DEFAULT)
    act = turbofan.get_active_config()
    if act:
        c.update(act)
    if cfg:
        c.update(cfg)
    return c


def _row(cfg: dict, r: dict, **extra) -> dict:
    """把一次设计点结果压成一行，供制表和画图"""
    pf, qm = r["性能"], cfg["qm"]
    b = pf["涵道比"]
    qm_tot = qm * (1.0 + b)
    row = {
        "F": pf["F"],
        "Fs": pf["F"] / qm_tot,          # N·s/kg（按总流量）
        "sfc": pf["sfc"],                 # kg/(N·h)
        # kg/(N·h) → lb/(lbf·h)：×2.20462/0.224809 = ×9.80665（正好等于 g）
        "sfc_lb": pf["sfc"] * 9.80665,
        "f": pf["f"],
        "B": b,
        "OPR": pf["总增压比"],
        "燃油": pf["燃油流量"],
        "T4": r["站位"]["4"]["T*"],       # 高压压气机出口
        "T6": r["站位"]["6"]["T*"],       # 低压涡轮出口
        # 图17 要按流道分解推力，这里必须把内外涵推力带给每一行，
        # 否则 get("涵道推力比", nan) 全是 NaN，画出来是一张空白图。
        "F_内涵": pf["F_内涵"], "F_外涵": pf["F_外涵"],
        "涵道推力比": pf["涵道推力比"],
        "T45": cfg["T45"],
        "π_fan": cfg["pi_fan"],
        "π_hpc": cfg["pi_hpc"],
    }
    row.update(extra)
    return row


# ---------------------------------------------------------------- 1. 涵道比
def sweep_B(b_list=None, cfg: dict | None = None) -> list[dict]:
    """涵道比 B 扫描

    预期（计划里写好的判 bug 尺子）：
        Fs 随 B 下降（外涵喷速低，平均单位推力被拉低）；
        sfc 随 B 下降但收益递减；B 过大时外涵喷管速度太低，反而开始拖累。
    """
    c = _cfg(cfg)
    b_list = b_list or [3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0, 6.68, 7.0, 7.5, 8.0]
    rows = []
    for b in b_list:
        cc = dict(c, B=b)
        r = turbofan.design_point(cc)
        rows.append(_row(cc, r, B设定=b))
    return rows


# ---------------------------------------------------------------- 2. 涡轮前温度
def sweep_T45(t_list=None, cfg: dict | None = None) -> list[dict]:
    """涡轮前温度 T4.5 扫描

    预期：F、Fs 随 T45 上升；sfc 下降但边际收益递减；受材料限制封顶 1850 K。
    """
    c = _cfg(cfg)
    t_list = t_list or [1400, 1450, 1500, 1550, 1600, 1650, 1700, 1750, 1801, 1850]
    rows = []
    for t in t_list:
        cc = dict(c, T45=float(t))
        # 小流量构型下，低涡轮前温度会算不出有效解（核心流量与喷管面积对不上，
        # 求解器会抛「无物理意义的解」）。曲线少一个点是可接受的，
        # 整张「生成全部图」被一个点搞崩不可接受——所以这里跳过失败点。
        try:
            r = turbofan.design_point(cc)
            if r["性能"]["F"] <= 0 or r["性能"]["sfc"] <= 0:
                continue
            rows.append(_row(cc, r))
        except Exception:
            continue
    return rows


# ---------------------------------------------------------------- 3. 压比二维
def sweep_pressure_ratio(fan_list=None, opr_list=None, cfg: dict | None = None):
    """风扇增压比 × 总增压比 二维扫描，返回 (fan_list, opr_list, grid)

    grid[j][i] 对应 (fan_list[i], opr_list[j]) 的 sfc。
    这一组是六项里最值钱的：能同时看出"风扇压比受叶尖速度限制"和
    "总压比最优点在材料上限之外"这两件事。
    """
    c = _cfg(cfg)
    fan_list = fan_list or [1.30, 1.40, 1.50, 1.60, 1.70, 1.80, 1.90, 2.00, 2.10, 2.20]
    opr_list = opr_list or [20, 24, 28, 32, 36, 40, 42, 44, 48]
    grid = []
    for opr in opr_list:
        line = []
        for pf in fan_list:
            cc = dict(c, pi_fan=pf, pi_hpc=opr / (pf * c["pi_bp"]))
            try:
                r = turbofan.design_point(cc)
                line.append(r["性能"]["sfc"])
            except Exception:
                line.append(float("nan"))
        grid.append(line)
    return fan_list, opr_list, grid


# ---------------------------------------------------------------- 4. 部件效率
def sweep_efficiency(delta: float = 0.03, cfg: dict | None = None) -> list[dict]:
    """部件效率敏感度排序

    对每个部件效率单独做 ±delta（相对）扰动，看 sfc 与 F 的变化幅度，
    最后按 |Δsfc| 排序。预期最敏感的是高压涡轮与风扇效率。
    """
    c = _cfg(cfg)
    base = turbofan.design_point(c)["性能"]
    params = ["eta_fan", "eta_bp", "eta_hpc", "eta_HPT", "eta_LPT"]
    names = {
        "eta_fan": "风扇效率", "eta_bp": "增压级效率", "eta_hpc": "高压压气机效率",
        "eta_HPT": "高压涡轮效率", "eta_LPT": "低压涡轮效率",
    }
    rows = []
    for p in params:
        for sign in (-1, +1):
            cc = dict(c)
            cc[p] = c[p] * (1.0 + sign * delta)
            r = turbofan.design_point(cc)["性能"]
            d_sfc = (r["sfc"] - base["sfc"]) / base["sfc"] * 100.0
            d_F = (r["F"] - base["F"]) / base["F"] * 100.0
            rows.append({
                "参数": p, "名称": names[p], "符号": sign,
                "变化%": sign * delta * 100,
                "sfc": r["sfc"], "Δsfc%": d_sfc,
                "F": r["F"], "ΔF%": d_F,
            })
    rows.sort(key=lambda x: -abs(x["Δsfc%"]))
    return rows


# ---------------------------------------------------------------- 5. 引气量
def sweep_bleed(total_list=None, cfg: dict | None = None, keep_thrust: bool = True):
    """冷却引气 + 飞机引气总量扫描

    **口径很重要，不然会得出反的结论。**
    固定 T45 扫描引气时，推力会跟着掉；于是「燃油降得比推力快」，
    sfc 反而变好看——这是部分负荷效应，不是「引气省油」。
    引气的真实代价是推力损失。

    所以默认走 keep_thrust=True：对每个引气量二分 T45，把推力补回设计值，
    给出「维持同样推力要把涡轮前温度提到多少」。这才是引气真正的账单。

    返回行里同时保留两个口径的列：
        sfc_fixT : 固定 T45 时的 sfc（会"假性变好"）
        T45_need : 维持设计推力所需的 T45
        dF_%     : 固定 T45 时相对基准的推力损失
    """
    c = _cfg(cfg)
    total_list = total_list or [0.0, 0.04, 0.08, 0.12, 0.16, 0.20]
    base_total = c["delta1"] + c["delta2"] + c["beta_bleed"]
    f_ref = turbofan.design_point(c)["性能"]["F"]

    def make(tot):
        k = tot / base_total if base_total > 0 else 0.0
        return dict(c, delta1=c["delta1"] * k, delta2=c["delta2"] * k,
                    beta_bleed=c["beta_bleed"] * k)

    rows = []
    for tot in total_list:
        cc = make(tot)
        r = turbofan.design_point(cc)
        row = _row(cc, r, 总引气=tot)
        row["sfc_fixT"] = r["性能"]["sfc"]
        row["dF_%"] = (r["性能"]["F"] - f_ref) / f_ref * 100.0
        if keep_thrust:
            # 二分 T45，使推力回到设计值。T45 单调影响推力，区间取宽一点
            lo, hi = c["T45"] - 400.0, c["T45"] + 400.0
            for _ in range(60):
                mid = 0.5 * (lo + hi)
                try:
                    fm = turbofan.design_point(dict(cc, T45=mid))["性能"]["F"]
                except Exception:
                    fm = f_ref * 2.0     # 算不出来就当推力太大，压低上界
                if fm < f_ref:
                    lo = mid
                else:
                    hi = mid
            r2 = turbofan.design_point(dict(cc, T45=0.5 * (lo + hi)))
            row["T45_need"] = 0.5 * (lo + hi)
            row["sfc_keepF"] = r2["性能"]["sfc"]
        rows.append(row)
    return rows


# ---------------------------------------------------------------- 6. 速度/高度
def _nan_row(**kw) -> dict:
    """不可行工况的统一占位行（画图时按 NaN 断开，不要连成假的连续曲线）"""
    base = {"F": float("nan"), "Fs": float("nan"), "sfc": float("nan"),
            "B": float("nan"), "N_LP": float("nan"), "N_HP": float("nan"),
            "可行": 0, "警告": "求解失败"}
    base.update(kw)
    return base


def sweep_Ma(ma_list=None, t45: float | None = None, cfg: dict | None = None) -> list[dict]:
    """速度特性（非设计点）：改 Ma，四个工作过程参数保持不变。

    固定几何发动机在某些低空大马赫数工况下**物理上就是无解**（喷管面积是按设计点
    定型的，到了海平面环境压力高 5 倍，流动匹配不上）。这类点记 NaN 并标 `可行=0`，
    不许硬凑成一个数——图上直接断开，报告里说明为什么断。
    """
    from . import offdesign
    c = _cfg(cfg)
    d = turbofan.design_point(c)
    t45 = t45 if t45 is not None else c["T45"]
    ma_list = ma_list or [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9]
    rows = []
    for ma in ma_list:
        try:
            r = offdesign.solve(d, c["H"], ma, t45)
        except RuntimeError:
            rows.append(_nan_row(Ma=ma, H=c["H"]))
            continue
        rows.append({
            "Ma": ma, "H": c["H"],
            "F": r["性能"]["F"],   # 统一用 N，显示时再 /1000
            "Fs": r["性能"]["Fs"],
            "sfc": r["性能"]["sfc"],
            "B": r["性能"]["涵道比"],
            "N_LP": r["解"]["N̄_LP"], "N_HP": r["解"]["N̄_HP"],
            "可行": 1, "警告": "、".join(r["警告"]),
        })
    return rows


def sweep_H(h_list=None, ma: float | None = None, t45: float | None = None,
            cfg: dict | None = None) -> list[dict]:
    """高度特性（非设计点）：改 H，四个工作过程参数保持不变"""
    from . import offdesign
    c = _cfg(cfg)
    d = turbofan.design_point(c)
    t45 = t45 if t45 is not None else c["T45"]
    ma = ma if ma is not None else c["Ma0"]
    h_list = h_list or [0, 2, 4, 6, 8, 10, 11, 11.34, 12, 13, 14, 15]
    rows = []
    for h in h_list:
        try:
            r = offdesign.solve(d, h, ma, t45)
        except RuntimeError:
            rows.append(_nan_row(H=h, Ma=ma))
            continue
        rows.append({
            "H": h, "Ma": ma,
            "F": r["性能"]["F"],   # 统一用 N，显示时再 /1000
            "Fs": r["性能"]["Fs"],
            "sfc": r["性能"]["sfc"],
            "B": r["性能"]["涵道比"],
            "N_LP": r["解"]["N̄_LP"], "N_HP": r["解"]["N̄_HP"],
            "可行": 1, "警告": "、".join(r["警告"]),
        })
    return rows


def _table(rows, cols, fmt=None, title=""):
    """打印终端表格（中文字宽按 2 算，否则列会歪）"""
    def w(s):
        return sum(2 if ord(ch) > 127 else 1 for ch in str(s))

    def cell(c, r):
        v = r[c]
        f = fmt.get(c) if fmt else None
        # 字符串列（如「名称」）不能套 %g，否则 "must be real number"
        return f % v if (f and isinstance(v, (int, float))) else str(v)

    fmt = fmt or {}
    widths = [max(w(c), max(w(cell(c, r)) for r in rows)) for c in cols]
    head = "  ".join(c + " " * (widths[i] - w(c)) for i, c in enumerate(cols))
    if title:
        print(f"\n{title}")
    print(head)
    print("-" * w(head))
    for r in rows:
        cells = []
        for i, c in enumerate(cols):
            s = cell(c, r)
            cells.append(s + " " * (widths[i] - w(s)))
        print("  ".join(cells))


if __name__ == "__main__":
    print("=" * 70)
    print("六项敏感性分析")
    print("=" * 70)

    _table(sweep_B(), ["B设定", "F", "Fs", "sfc", "OPR", "T4"],
           {"B设定": "%.2f", "F": "%.0f", "Fs": "%.2f", "sfc": "%.5f",
            "OPR": "%.2f", "T4": "%.1f"},
           "【1】涵道比 B")

    _table(sweep_T45(), ["T45", "F", "Fs", "sfc", "f", "T6"],
           {"T45": "%.0f", "F": "%.0f", "Fs": "%.2f", "sfc": "%.5f",
            "f": "%.5f", "T6": "%.1f"},
           "【2】涡轮前温度 T4.5*")

    fans, oprs, g = sweep_pressure_ratio()
    print("\n【3】风扇增压比 × 总增压比 → sfc")
    print("      " + "".join(f"{f:>8.2f}" for f in fans))
    for j, opr in enumerate(oprs):
        print(f"OPR{opr:>3} " + "".join(f"{v:>8.5f}" for v in g[j]))

    _table(sweep_efficiency(), ["名称", "变化%", "Δsfc%", "ΔF%"],
           {"变化%": "%+.0f", "Δsfc%": "%+.3f", "ΔF%": "%+.3f"},
           "【4】部件效率 ±3% 敏感度排序")

    _table(sweep_bleed(), ["总引气", "F", "Fs", "sfc", "f"],
           {"总引气": "%.2f", "F": "%.0f", "Fs": "%.2f", "sfc": "%.5f", "f": "%.5f"},
           "【5】引气总量")

    _table(sweep_Ma(), ["Ma", "F", "Fs", "sfc", "B", "N_LP", "N_HP"],
           {"Ma": "%.2f", "F": "%.0f", "Fs": "%.2f", "sfc": "%.5f",
            "B": "%.3f", "N_LP": "%.4f", "N_HP": "%.4f"},
           "【6a】速度特性（H=11.34 km）")

    _table(sweep_H(), ["H", "F", "Fs", "sfc", "B", "N_LP", "N_HP"],
           {"H": "%.2f", "F": "%.0f", "Fs": "%.2f", "sfc": "%.5f",
            "B": "%.3f", "N_LP": "%.4f", "N_HP": "%.4f"},
           "【6b】高度特性（Ma=0.8）")
