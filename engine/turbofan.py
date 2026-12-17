"""大涵道比分别排气双轴涡扇发动机 设计点热力计算

依据
----
教材《民用航空燃气涡轮发动机原理》第 11 章。注意两件事：
  · 11.4 节「分别排气涡扇」全文只有一句话——和 11.3 混排类似，去掉混合室，
    推力为内涵与外涵推力之和。所以本模块按 11.3 的部件顺序建，把混合室删掉。
  · 11.3 书上印的油气比 f=0.0358 与它自己的能量平衡式（11.17）反算的 0.0318
    对不上（OCR 或印误），所以 f 一律按能量平衡重新算，不照抄书上数字。

站位编号（本书涡扇体系，和 11.2 涡喷的 0-1-2-3-4-5 不是一套，别混）
    0    远场
    2    进气道出口 = 风扇进口
    22   风扇出口（内涵）= 增压级进口
    13   风扇出口（外涵）= 外涵喷管进口
    3    增压级出口 = 高压压气机进口
    4    高压压气机出口 = 燃烧室进口
    45   燃烧室出口 = 高压涡轮进口   ← 题给的「燃烧室出口总温」就是这里的 1801 K
    5    高压涡轮出口
    6    低压涡轮出口 = 内涵喷管进口
    9    内涵喷管出口
    19   外涵喷管出口

构型（三分压机，双轴）
    低压轴：风扇 + 增压级    ← 由低压涡轮驱动，与 CFM56 一致
    高压轴：高压压气机      ← 由高压涡轮驱动
    增压级挂哪根轴由 bp_on_lp_shaft 控制，默认挂低压轴（物理上合理，
    因为增压级压的是风扇后的内涵气流，放在风扇后方同一根轴上更顺）

冷却引气模型（沿用教材 11.3）
    δ1 从高压压气机出口引出冷却高压涡轮，δ2 引出冷却低压涡轮，
    β 为飞机引气。引气先在混合器里和主流掺混，再一起进入涡轮膨胀，
    所以涡轮进口温度要先按能量平衡做一次掺混平均。
"""

import math

from . import atmos, enthalpy, gases, nozzle

# 站位编号说明（统一用「短码」，两个模块共用同一套 key，画图和导表才不会各说各话）
# 注意：这一套是**涡扇**编号（教材 11.3/11.4）；涡喷那套（11.2）是 0-1-2-3-4-5，
# 同名数字在两边含义不同，看代码时先确认在哪个模块。
STATION_LABELS = {
    "2":  "进气道出口／风扇进口",
    "22": "风扇出口（内涵）",
    "13": "风扇出口（外涵）",
    "3":  "增压级出口",
    "4":  "高压压气机出口",
    "45": "燃烧室出口（＝高压涡轮进口）",
    "4a": "高压涡轮导向器后（掺混冷却气）",
    "5":  "高压涡轮出口",
    "4c": "低压涡轮进口（掺混低压冷却气）",
    "6":  "低压涡轮出口",
    "9":  "内涵喷管出口",
    "19": "外涵喷管出口",
}

# 设计点默认参数（任务书公式换算得到的那组）
DEFAULT = {
    # ---- 飞行条件与总体参数 ----
    "H": 11.34,          # km  飞行高度（任务书公式换算）
    "Ma0": 0.80,         # 飞行马赫数
    "qm": 20.0,         # kg/s 内涵空气流量（对应风扇直径 1.77 m，CFM56 量级） 内涵空气流量（外涵流量 = B·qm）
    "B": 6.68,           # 涵道比（任务书公式换算）
    "T45": 1801.0,       # K  燃烧室出口总温（任务书公式换算）

    # ---- 工作过程参数 ----
    # 总增压比 = 1.70 × 1.70 × 14.53 = 42.0
    # 为什么是 42 而不是扫描出来的更大值：在 T45=1801 K 固定的前提下，sfc 随总增压比
    # 单调下降，数学上没有内部最优，真正的约束是高压压气机出口温度（材料/盘件），
    # OPR=42 时 HPC 出口 793 K，已接近第四代粉末高温合金压气机盘的使用上限。
    # 风扇增压比 1.70 是 B=6.68 大涵道比风扇的现实值（Trent 800 量级），
    # 再高叶尖切线速度就超了，虽然模型里 sfc 还能更好看，但那是假的。
    "pi_fan": 1.70,      # 风扇增压比
    "pi_bp": 1.70,       # 增压级增压比（几乎不影响 sfc，只在高/低压轴之间移功）
    "pi_hpc": 14.53,     # 高压压气机增压比

    # ---- 总压恢复系数 ----
    "sigma_in": 0.97,    # 进气道（教材 11.3 对 Ma≤1 取 σ_i,max=0.97）
    "sigma_b": 0.97,     # 燃烧室
    "sigma_bypass": 0.98,  # 外涵道
    "sigma_e_core": 0.98,  # 内涵尾喷管
    "sigma_e_bypass": 0.98,  # 外涵尾喷管

    # ---- 部件效率 ----
    "eta_fan": 0.90,
    "eta_bp": 0.89,
    "eta_hpc": 0.87,
    "eta_b": 0.98,
    "eta_HPT": 0.90,
    "eta_LPT": 0.91,
    "eta_mhp": 0.98,     # 高压轴机械效率
    "eta_mlp": 0.98,     # 低压轴机械效率

    # ---- 引气与功率提取 ----
    "delta1": 0.10,      # 冷却高压涡轮（1801 K 下取 10%，比教材的 5% 大）
    "delta2": 0.05,      # 冷却低压涡轮
    "beta_bleed": 0.01,  # 飞机引气
    "ct0": 3.0,          # kJ/kg 相对功率提取系数（教材取 3.0）

    "bp_on_lp_shaft": True,
}


_ACTIVE_CONFIG: dict | None = None


def set_active_config(cfg: dict | None) -> None:
    """设置「当前生效」的设计点参数（传 None 恢复默认）

    为什么需要这个全局钩子：界面改了参数之后，出图模块 plots/ 和敏感性模块
    各自独立调用 design_point()，它们拿到的都是模块默认值——结果界面上把
    内涵流量从 100 改成 50，点「生成全部图」出来的包线图还是 100 kg/s 的老数据。

    与其让十几个出图函数各自接受一个 design 形参（漏一个就又不一致），
    不如在这里放一个生效配置，所有下游自动跟随。
    """
    global _ACTIVE_CONFIG
    _ACTIVE_CONFIG = dict(cfg) if cfg else None


def get_active_config() -> dict | None:
    """读回当前生效的覆盖配置（没设置过则返回 None）"""
    return dict(_ACTIVE_CONFIG) if _ACTIVE_CONFIG else None


def design_point(cfg: dict | None = None) -> dict:
    """大涵道比分别排气涡扇设计点热力计算"""
    c = dict(DEFAULT)
    if _ACTIVE_CONFIG:
        c.update(_ACTIVE_CONFIG)
    if cfg:
        c.update(cfg)

    g_air = gases.GAMMA_AIR
    g_gas = gases.GAMMA_GAS
    cp_a = gases.CP_AIR
    cp_g = gases.CP_GAS
    m_air = (g_air - 1.0) / g_air

    qm = c["qm"]
    B = c["B"]
    d1, d2, beta = c["delta1"], c["delta2"], c["beta_bleed"]
    core_frac = 1.0 - beta - d1 - d2      # 进入燃烧室的那部分空气比例

    # ================================================== (1) 0 截面与进气道
    fl = atmos.flight_conditions(c["H"], c["Ma0"])
    t0, p0, v0, pa = fl["T0"], fl["p0"], fl["V0"], fl["p0"]
    t2 = fl["T0*"]
    p2 = c["sigma_in"] * fl["p0*"]

    # ================================================== (2) 风扇
    # 内涵和外涵是同一排风扇叶片，增压比相同、总温升相同，只是流量不同
    p22 = c["pi_fan"] * p2
    t22 = t2 * (1.0 + (c["pi_fan"] ** m_air - 1.0) / c["eta_fan"])
    w_fan = cp_a * (t22 - t2)             # 每千克空气的风扇耗功

    # 外涵气流只受风道总压损失，温度不变
    p13 = c["sigma_bypass"] * p22
    t13 = t22

    # ================================================== (3) 增压级
    p3 = c["pi_bp"] * p22
    t3 = t22 * (1.0 + (c["pi_bp"] ** m_air - 1.0) / c["eta_bp"])
    w_bp = cp_a * (t3 - t22)

    # ================================================== (4) 高压压气机
    p4 = c["pi_hpc"] * p3
    t4 = t3 * (1.0 + (c["pi_hpc"] ** m_air - 1.0) / c["eta_hpc"])
    w_hpc = cp_a * (t4 - t3)

    # ================================================== (5) 燃烧室
    t45 = c["T45"]
    p45 = c["sigma_b"] * p4
    # 油气比用**查表法**（燃气等温焓差），与教材 11.2/11.3 和本设计的涡喷模型同一口径。
    # 之前这里是等价比热简式，和涡喷那边不一致，同一个报告里两套算法说不过去。
    # 简式在 1800 K 附近会低估 f（把变比热的 cp 当常数），差几个百分点。
    f = enthalpy.air_fuel_ratio(t4, t45, c["eta_b"], gases.HU)
    qm_fuel = f * qm * core_frac          # 实际燃油流量（只对进燃烧室的那部分空气喷油）

    # ================================================== (6) 高压涡轮
    # 先把 δ1 冷却空气掺进主流，再算混合后的涡轮进口总温
    frac_4a = core_frac * (1.0 + f) + d1          # W4a / Wc
    t4a = (core_frac * (1.0 + f) * cp_g * t45 + d1 * cp_a * t4) / (cp_g * frac_4a)
    # 功率平衡：高压涡轮发出的功 = 高压压气机耗功 / 机械效率
    dT_hpt = (w_hpc) / (cp_g * frac_4a * c["eta_mhp"])
    t5 = t4a - dT_hpt
    base = 1.0 - dT_hpt / (t4a * c["eta_HPT"])
    pi_hpt = base ** (-g_gas / (g_gas - 1.0))
    p5 = p45 / pi_hpt

    # ================================================== (7) 低压涡轮
    frac_4c = core_frac * (1.0 + f) + d1 + d2     # W4c / Wc
    t4c = (frac_4a * cp_g * t5 + d2 * cp_a * t4) / (cp_g * frac_4c)
    # 低压涡轮要同时拖动：外涵+内涵风扇、增压级、以及附件功率提取
    if c["bp_on_lp_shaft"]:
        w_lp = w_fan * (1.0 + B) + w_bp + c["ct0"] / c["eta_mlp"]
        hp_extra = 0.0
    else:
        w_lp = w_fan * (1.0 + B) + c["ct0"] / c["eta_mlp"]
        hp_extra = w_bp
    dT_lpt = w_lp / (cp_g * frac_4c * c["eta_mlp"])
    t6 = t4c - dT_lpt
    base_l = 1.0 - dT_lpt / (t4c * c["eta_LPT"])
    pi_lpt = base_l ** (-g_gas / (g_gas - 1.0))
    p6 = p5 / pi_lpt

    # ================================================== (8) 尾喷管
    # 内涵：燃气，γ=1.33
    noz_c = nozzle.exit_flow(p6, t6, pa, g_gas, c["sigma_e_core"])
    qm_g = qm * frac_4c                       # 内涵排气流量
    a9 = nozzle.area_from_flow(qm_g, noz_c)

    # 外涵：纯空气，γ=1.4（σ_bypass 已在风扇出口扣过）
    noz_b = nozzle.exit_flow(p13, t13, pa, g_air, 1.0)
    qm_b = B * qm
    a19 = nozzle.area_from_flow(qm_b, noz_b)

    # ================================================== (9) 推力与耗油率
    # 两股气流的动量项 + 压力项之和，减去全部进气动量
    mom_c = qm_g * noz_c["V"] + (noz_c["p"] - pa) * a9
    mom_b = qm_b * noz_b["V"] + (noz_b["p"] - pa) * a19
    mom_in = (qm + qm_b) * v0
    F = mom_c + mom_b - mom_in

    # 分股净推力（各自扣掉自己的进气动量；飞机引气那部分动量不产生推力，
    # 统一计入内涵一侧的差额里）
    F_cold = mom_b - qm_b * v0
    F_hot = F - F_cold

    # 设计点必须自洽：喷管出口总压一旦低于环境背压，气流根本排不出去。
    # nozzle.exit_flow 里为了 Newton 迭代稳定，把这种情况换成了「几乎流不动」的
    # 软边界（q(λ) 压到 1e-3），于是面积反算会爆成天文数字，推力变成 −1e8 量级的负数。
    # 那是给迭代过程用的中间态，绝不能当设计结果返回——参数扫描扫出来的
    # π_fan=2.5、H=0 这类工况就是踩到了这里。
    if __import__("os").environ.get("TF_DEBUG"):
        print(f"  T4={t4:.1f} T45={t45:.1f} T4a={t4a:.1f} T5={t5:.1f} T4c={t4c:.1f} T6={t6:.1f}")
        print(f"  p4={p4:.0f} p45={p45:.0f} p5={p5:.0f} p6={p6:.0f}")
        print(f"  pi_HPT={pi_HPT:.3f} pi_LPT={pi_LPT:.3f}  pi_b_core={p6*c['sigma_e_core']/pa:.3f}")
        print(f"  w_hpc={w_hpc:.1f} dT_hpt={d_t_hpt:.1f} dT_lpt={d_t_lpt:.1f}")
        print(f"  T2={t2:.1f} T22={t22:.1f} T3={t3:.1f} B={B:.2f} w_lp={w_lp:.1f} "
              f"w_fan={w_fan:.1f} cp_a={cp_a}")
    for nm, nz in (("内涵", noz_c), ("外涵", noz_b)):
        if nz.get("反向压差"):
            raise ValueError(
                f"该构型在设计点无物理意义：{nm}喷管出口总压 "
                f"{nz['p*']:.0f} Pa 低于环境背压 {pa:.0f} Pa"
                f"（压比 {nz['π_b']:.2f}），气流排不出去，只能倒灌。"
                f"请提高风扇/增压级压比，或降低飞行高度。"
            )

    Fs_core = F / qm                  # 按内涵流量
    Fs_total = F / (qm * (1.0 + B))   # 按总流量
    sfc = 3600.0 * qm_fuel / F        # kg/(N·h)

    # ---------------------------------------------------------- 物理合理性提示
    # 这些不是计算错误，而是「算得出来、但工程上讲不通」的工况。
    # 按用户要求：不拒绝求解，只把情况记进 warnings 交给界面逐条显示。
    warn = []
    if t45 > 1900.0:
        warn.append(f"涡轮前温度 {t45:.0f} K 超出第四代单晶叶片的使用上限（约 1900 K）")
    if t45 > 2000.0:
        warn.append("该温度已超过现役材料能承受的量级，结果只能当作数学解看")
    _col = d1 + d2 + beta
    if _col > 0.25:
        warn.append(f"冷却与引气合计 {_col * 100:.0f}%，超过 25% 时有贫油熄火风险")
    if noz_c.get("π_b", 9) < 1.10 and not noz_c.get("反向压差"):
        warn.append(f"内涵喷管压比仅 {noz_c['π_b']:.2f}，已进入亚临界区，"
                    "剩余压力没能转成推力，A9 会急剧放大")
    if B > 12.0:
        warn.append(f"涵道比 {B:.1f} 超出民用大涵道比涡扇的现役上限（约 12）")
    # 冷却气必须真的比被冷却的燃气冷，否则「冷却」是假的。
    # 随机撒点时撞到过：π_hpc 取到 22 时压气机出口 1092 K，比高压涡轮出口
    # 的 1089 K 还高，掺进去反而把燃气加热了，模型却照样算完不吭声。
    if d1 > 0 and t4 >= t5:
        warn.append(f"高压压气机出口 {t4:.0f} K 已不低于高压涡轮出口 {t5:.0f} K，"
                    "所谓冷却引气其实比燃气还热，冷却模型失效")
    if d2 > 0 and t4 >= t4c:
        warn.append(f"低压涡轮进口 {t4c:.0f} K 不高于冷却气源 {t4:.0f} K，"
                    "低压涡轮的冷却掺混无意义")
    if c["Ma0"] > 1.0:
        warn.append(f"来流 Ma {c['Ma0']:.2f} 是超声速，但本模型对进气道一律取固定"
                    f"总压恢复 σ={c['sigma_in']:.2f}，没有计入激波损失；"
                    "超声速工况的推力会被高估，结果仅供参考")
    elif c["Ma0"] > 0.90:
        warn.append(f"来流 Ma {c['Ma0']:.2f} 已接近超声速，进气道总压恢复仍按"
                    f"σ={c['sigma_in']:.2f} 固定取值，精度下降")

    return {
        "输入": c,
        "警告": warn,
        "来流": {"T0": t0, "p0": p0, "V0": v0, "T0*": fl["T0*"], "p0*": fl["p0*"]},
        # 每个站位都带质量流量：GUI 和报告都要看「这一站有多少气在流」，
        # 只给总温总压时，把内涵流量从 100 改成 50 界面上什么都看不出来。
        #
        # 口径提醒：qm 是内涵进口空气流量，但只有 core_frac（84%）真正进燃烧室，
        # 其余是去冷却的抽气。燃烧室出口流量 = core_frac·qm·(1+f)，
        # 冷却气是在涡轮导向器后才掺回来的，所以 4a/4c 反而比 45 大。
        "站位": {
            "2":  {"T*": t2,  "p*": p2,  "qm": qm},
            "22": {"T*": t22, "p*": p22, "qm": qm},
            "13": {"T*": t13, "p*": p13, "qm": qm_b},
            "3":  {"T*": t3,  "p*": p3,  "qm": qm},
            "4":  {"T*": t4,  "p*": p4,  "qm": qm},
            "45": {"T*": t45, "p*": p45, "qm": qm * core_frac * (1.0 + f)},
            "4a": {"T*": t4a, "p*": p45, "qm": qm * frac_4a},
            "5":  {"T*": t5,  "p*": p5,  "qm": qm * frac_4a},
            "4c": {"T*": t4c, "p*": p5,  "qm": qm * frac_4c},
            "6":  {"T*": t6,  "p*": p6,  "qm": qm_g},
        },
        "喷管": {
            "内涵": noz_c, "外涵": noz_b,
            "内涵喷口面积": a9, "外涵喷口面积": a19,
            "内涵排气流量": qm_g, "外涵排气流量": qm_b,
        },
        "性能": {
            "涵道比": B,
            "总增压比": c["pi_fan"] * c["pi_bp"] * c["pi_hpc"],
            "f": f,
            "燃油流量": qm_fuel,
            "风扇耗功": w_fan,
            "增压级耗功": w_bp,
            "高压压气机耗功": w_hpc,
            "低压涡轮功需求": w_lp,
            "π_HPT": pi_hpt, "π_LPT": pi_lpt,
            "ΔT_HPT": dT_hpt, "ΔT_LPT": dT_lpt,
            "F": F, "F_内涵": F_hot, "F_外涵": F_cold,
            "涵道推力比": F_cold / F_hot,
            "Fs_内涵": Fs_core, "Fs_总": Fs_total,
            "sfc": sfc,
        },
    }


def _fmt(d: dict, indent: int = 2) -> str:
    pad = " " * indent
    out = []
    for k, v in d.items():
        if isinstance(v, dict):
            out.append(f"{pad}{k}:")
            out.append(_fmt(v, indent + 2))
        elif isinstance(v, float):
            out.append(f"{pad}{k:<18s} = {v:>14.6g}")
        else:
            out.append(f"{pad}{k:<18s} = {v}")
    return "\n".join(out)


if __name__ == "__main__":
    r = design_point()
    print("=" * 66)
    print("大涵道比分别排气双轴涡扇 设计点")
    print("=" * 66)
    print(_fmt(r["来流"]))
    print("-" * 66)
    print(_fmt(r["站位"]))
    print("-" * 66)
    print(_fmt({k: v for k, v in r["喷管"].items() if not isinstance(v, dict)}))
    print("-" * 66)
    print(_fmt(r["性能"]))
