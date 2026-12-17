"""单轴涡喷发动机设计点热力计算（教材 11.2 节）

这是整个课设的「标定件」(golden case)。教材 11.2 给了一个完整算例：
    H=0, Ma=0, qm=65 kg/s, π_c=8.75, T3*=1188 K
    σ_in=1.0, η_c=0.775, σ_b=0.905, ζ_b=0.97, η_T=0.874
    v_col=0.03, η_m=0.97, σ_e=0.93
教材答案：f=0.01653、ΔT_T=289 K、T4*=899 K、π_T=3.7235、p4*=215 481 Pa、
          p5*=200 397 Pa、π_b=1.978、p5=108 291 Pa、V5=542.6 m/s、
          A5=0.2417 m²、F=36 495 N、Fs=561.5、sfc=0.1028 kg/(N·h)

注意站位编号（教材 11.2 的渦喷体系，和 11.3 的涡扇体系不一样！）：
    0  远场 / 进气道入口
    1  进气道出口 = 压气机进口
    2  压气机出口 = 燃烧室进口
    3  燃烧室出口 = 涡轮进口   ← T3* 是涡轮进口温度，不是压气机出口
    4  涡轮出口 = 喷管进口
    5  喷管出口

涡扇那套编号是 0-2-3-4-...，两套不要混。报告里我会统一声明用哪一套。
"""

import math

from . import atmos, enthalpy, gasdynamics, gases

# 教材 11.2 的全部给定条件（作为 golden case 的默认值）
GOLDEN_INPUT = {
    "H": 0.0,            # km
    "Ma0": 0.0,
    "qm": 65.0,          # kg/s 空气流量
    "pi_c": 8.75,        # 压气机增压比
    "T3": 1188.0,        # K 燃烧室出口（涡轮进口）总温
    "sigma_in": 1.0,     # 进气道总压恢复系数
    "eta_c": 0.775,      # 压气机等熵效率
    "sigma_b": 0.905,    # 燃烧室总压恢复系数
    "zeta_b": 0.97,      # 燃烧室放热系数
    "eta_T": 0.874,      # 涡轮等熵效率
    "v_col": 0.03,       # 冷却空气系数（占总空气流量的比例）
    "eta_m": 0.97,       # 机械效率
    "sigma_e": 0.93,     # 喷管总压恢复系数
    # 查表法得到的油气比；None 表示用等价比热简式自己算
    "f_table": 0.01653,
}


def air_fuel_ratio_simple(t2: float, t3: float, zeta_b: float) -> float:
    """等价比热简式求油气比（教材 11.3 用的形式）

        f = (cp_g·T3* − cp_a·T2*) / (ζ_b·Hu − cp_g·T3*)

    注意：这个式子在高涡轮前温度下会比查表法偏低或偏高（本例偏高约 15%），
    原因是它把变比热效应整个丢掉了。教材 11.3 用它是因为那里的温度工况合适。
    报告里两个方法都列，并说明差异来源——这本身就是一个能写分析的点。
    """
    num = gases.CP_GAS * t3 - gases.CP_AIR * t2
    den = zeta_b * gases.HU - gases.CP_GAS * t3
    return num / den


def design_point(cfg: dict | None = None) -> dict:
    """单轴涡喷设计点热力计算，返回全部站位参数和性能

    参数 cfg 缺项时用教材 11.2 的给定值补齐，所以直接 `design_point()` 就是
    在复现教材算例。
    """
    c = dict(GOLDEN_INPUT)
    if cfg:
        c.update(cfg)

    # ---------------------------------------------------------- (1) 进气道
    # 来流条件：地面静止时 T0*=T0, p0*=p0
    fl = atmos.flight_conditions(c["H"], c["Ma0"])
    t0, p0, t0t, p0t, v0 = fl["T0"], fl["p0"], fl["T0*"], fl["p0*"], fl["V0"]

    # 进气道出口（压气机进口）。Ma0<=1 时总温不变，只损失总压
    t1t = t0t
    p1t = c["sigma_in"] * p0t

    # ---------------------------------------------------------- (2) 压气机
    # 等熵压缩 + 效率修正：T2* = T1*·[1 + (π^((γ−1)/γ) − 1)/η_c]
    pi_c = c["pi_c"]
    p2t = pi_c * p1t
    tau_c = pi_c ** ((gases.GAMMA_AIR - 1.0) / gases.GAMMA_AIR)
    t2t = t1t * (1.0 + (tau_c - 1.0) / c["eta_c"])
    # 压气机耗功（按 1 kg 空气计，kJ/kg）
    w_comp = gases.CP_AIR * (t2t - t1t)

    # ---------------------------------------------------------- (3) 燃烧室
    t3t = c["T3"]
    p3t = c["sigma_b"] * p2t

    # 油气比：**查表法**（燃气等温焓差），和教材 11.2、课程设计示例一致。
    # 等价比热简式给的 f 会高 15%（0.0190 vs 0.0165），因为 1188 K 附近变比热
    # 效应已经很明显，简式把 cp 当成常数必然偏高。简式只留作对照。
    f_simple = air_fuel_ratio_simple(t2t, t3t, c["zeta_b"])
    f = enthalpy.air_fuel_ratio(t2t, t3t, c["zeta_b"], gases.HU)

    # ---------------------------------------------------------- (4) 涡轮
    # 功率平衡：涡轮输出功 = 压气机耗功 / 机械效率
    #   cp_g·(1 + f − v_col)·ΔT_T = cp_a·(T2* − T1*)/η_m
    # 注意分母里的 (1 + f − v_col)：燃气流量不是空气流量，还要扣掉冷却引气
    dT_T = (gases.CP_AIR * (t2t - t1t)) / (
        c["eta_m"] * gases.CP_GAS * (1.0 + f - c["v_col"])
    )
    t4t = t3t - dT_T
    # 涡轮落压比：由等熵效率反解
    #   π_T = [1 − ΔT_T/(T3*·η_T)]^(−γ'/(γ'−1))
    gamma_g = gases.GAMMA_GAS
    base = 1.0 - dT_T / (t3t * c["eta_T"])
    pi_T = base ** (-gamma_g / (gamma_g - 1.0))
    p4t = p3t / pi_T

    # ---------------------------------------------------------- (5) 喷管
    p5t = c["sigma_e"] * p4t
    t5t = t4t                     # 喷管内绝热，总温不变
    pa = p0                        # 环境背压（本设计里就是飞行高度静压）
    pi_b = p5t / pa                # 可用落压比
    pi_cr = gasdynamics.critical_pressure_ratio(gamma_g)
    beta = gasdynamics.beta_cr(gamma_g)
    choked = pi_b > pi_cr

    if choked:
        # 超临界：喷口达到临界，出口 M=1、λ=1，出口静压高于背压
        lam5 = 1.0
        p5 = beta * p5t
    else:
        # 亚临界：出口静压等于背压，λ 由压比反解
        p5 = pa
        # p/p* = (1 − b·λ²)^(γ/(γ−1))  →  λ = sqrt((1 − (p/p*)^((γ−1)/γ)) / b)
        b = (gamma_g - 1.0) / (gamma_g + 1.0)
        lam5 = math.sqrt(
            (1.0 - (p5 / p5t) ** ((gamma_g - 1.0) / gamma_g)) / b
        )

    a_cr = gasdynamics.critical_speed(t5t, gamma_g)   # 临界声速
    v5 = lam5 * a_cr                                  # 出口速度 V = λ·a_cr
    q5 = gasdynamics.q_lambda(lam5, gamma_g)

    # 燃气流量：空气 + 燃油 − 冷却引气（引气被抽走去冷涡轮，不产生推力）
    qm_g = c["qm"] * (1.0 + f - c["v_col"])

    # 由流量公式反算喷口面积：A = qm_g·√T5* / (K·p5*·q(λ5))
    k = gasdynamics.k_flow(gamma_g)
    a5 = qm_g * math.sqrt(t5t) / (k * p5t * q5)

    # ---------------------------------------------------------- (6) 推力
    # 动量 + 压力项（物理上透明的写法，主用这个）
    f_momentum = qm_g * v5 + (p5 - pa) * a5 - c["qm"] * v0

    # 教材写法：F = A5·p*·[f(λ5) − pa/p*]，用来交叉验证，两种算法必须一致
    f_lambda = a5 * p5t * (gasdynamics.f_lambda(lam5, gamma_g) - pa / p5t)

    fs = f_momentum / c["qm"]              # 单位推力 N·s/kg
    # 耗油率：扣掉冷却引气的那部分燃油（引气不产生推力却带着热量跑掉了）
    sfc = 3600.0 * f * (1.0 - c["v_col"]) / fs   # kg/(N·h)

    return {
        "输入": c,
        "来流": {"T0": t0, "p0": p0, "T0*": t0t, "p0*": p0t, "V0": v0},
        "站位": {
            "T1*": t1t, "p1*": p1t,
            "T2*": t2t, "p2*": p2t,
            "T3*": t3t, "p3*": p3t,
            "T4*": t4t, "p4*": p4t,
            "T5*": t5t, "p5*": p5t,
            "p5": p5,  "V5": v5,
        },
        "性能": {
            "f": f,
            "f_简式": f_simple,
            "ΔT_T": dT_T,
            "π_T": pi_T,
            "π_b": pi_b,
            "壅塞": choked,
            "λ5": lam5,
            "A5": a5,
            "qm_g": qm_g,
            "F_动量法": f_momentum,
            "F_函数法": f_lambda,
            "F": f_momentum,
            "Fs": fs,
            "sfc": sfc,
            "w_comp": w_comp,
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
            out.append(f"{pad}{k:<12s} = {v:>14.6g}")
        else:
            out.append(f"{pad}{k:<12s} = {v}")
    return "\n".join(out)


if __name__ == "__main__":
    r = design_point()
    print("=" * 62)
    print("教材 11.2 单轴涡喷设计点（golden case 复现）")
    print("=" * 62)
    print(_fmt(r["站位"]))
    print("-" * 62)
    print(_fmt(r["性能"]))
