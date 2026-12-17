"""排气方式：分开排气 vs 混合排气

教材 11.3 讲的是混合排气涡扇（外涵气流与内涵燃气在混合室里掺混后由单一喷管排出），
教材任务书要求的是分开排气（两股气流各走各的喷管）。两种方式必须在同一个模型里
都算得出来，才能做定量对比——之前的报告里只有一个凭印象写的「差 8.3%」，那是假的。

混合室的正确建模（等压混合）
----------------------------
外涵压力低、内涵压力高，直接掺混是不守恒的。真实发动机是让两股气流先在
**各自喷管里膨胀到同一个静压 p_m（混合室压力）**，再在等截面混合室里掺混。

    · 两股各自等熵膨胀到 p_m：得出口速度 V_c、V_b 和喷口面积 A_c、A_b
    · 动量守恒（等截面、忽略壁面摩擦）：
          (ṁ_c + ṁ_b)·V_m = ṁ_c·V_c + ṁ_b·V_b
      →  V_m = (ṁ_c·V_c + ṁ_b·V_b) / ṁ_m
    · 能量守恒（用总温最方便，总焓 = cp·T*）：
          ṁ_m·cp_m·T_m* = ṁ_c·cp_g·T_c* + ṁ_b·cp_a·T_b*
    · 静温：T_m = T_m* − V_m²/(2·cp_m)
    · 总压：p_m* = p_m·(T_m*/T_m)^(γ_m/(γ_m−1))

之前我用「流量加权平均总压」去简化，算出 483 kN 的荒谬结果（分开排气才 137 kN），
就是因为漏掉了动量方程——掺混过程有很大的机械能损失，总压必然下降，
加权平均只会给出偏高的假压力。

p_m 怎么取
----------
p_m 是设计变量：取低了，两股膨胀不出来（壅塞，出口静压高于 p_m，掺混不成立）；
取高了，膨胀不充分，剩余压比留给出口喷管，推力受影响。给定范围内扫一遍取最大推力。
"""

import math

from . import gasdynamics, nozzle

# 空气与燃气的物性（kJ / kg·K）
CP_AIR = 1.005
CP_GAS = 1.158
R_KJ = 0.287


def _expand_to(qm: float, t_t: float, p_t: float, p_m: float,
               gamma: float) -> dict:
    """把一股气流从总压 p_t 膨胀到静压 p_m，返回速度与所需喷口面积

    若 p_m 低于该股流的临界压力，则喷口壅塞、出口静压高于 p_m，
    混合室压力就不可能真降到 p_m——这种情况返回 壅塞=True 让上层排除。
    """
    pi_cr = gasdynamics.critical_pressure_ratio(gamma)
    if p_m >= p_t:
        # 混合室压力比该股总压还高——气流膨胀不到「更高」的压力，不是壅塞而是根本不成立
        return {"壅塞": True, "V": 0.0, "A": 0.0}
    pi = p_t / p_m
    if pi > pi_cr:
        return {"壅塞": True, "V": 0.0, "A": 0.0}

    lam = math.sqrt((1.0 - (p_m / p_t) ** ((gamma - 1.0) / gamma))
                    / ((gamma - 1.0) / (gamma + 1.0)))
    v = lam * gasdynamics.critical_speed(t_t, gamma)
    q = gasdynamics.q_lambda(lam, gamma)
    if q < 1e-6:
        # p_m 几乎等于该股总压时 q→0、面积→∞，物理上等于「根本不需要膨胀」，
        # 这种混合压力没有意义，直接判不可用，否则会除零。
        return {"壅塞": False, "V": v, "A": float("inf"), "λ": lam}
    a = qm * math.sqrt(t_t) / (gasdynamics.k_flow(gamma) * p_t * q)
    return {"壅塞": False, "V": v, "A": a, "λ": lam}


def mix(qm_core_g: float, t_core_t: float, p_core_t: float,
        qm_bp: float, t_bp_t: float, p_bp_t: float,
        p_m: float, pa: float, sigma_mix: float = 0.98) -> dict:
    """在混合室压力 p_m 下做等压掺混，返回掺混后的气流状态（不含出口喷管）

    qm_core_g : 内涵燃气流量（含燃油、已扣冷却引气）kg/s
    qm_bp     : 外涵空气流量 kg/s
    p_m       : 混合室静压 Pa（设计变量）
    """
    core = _expand_to(qm_core_g, t_core_t, p_core_t, p_m, 1.33)
    bp = _expand_to(qm_bp, t_bp_t, p_bp_t, p_m, 1.40)
    if core["壅塞"] or bp["壅塞"]:
        return {"可用": False, "p_m": p_m,
                "原因": "内涵壅塞" if core["壅塞"] else "外涵壅塞"}

    qm_m = qm_core_g + qm_bp
    # 动量守恒定掺混速度（等截面、忽略摩擦）
    v_m = (qm_core_g * core["V"] + qm_bp * bp["V"]) / qm_m
    # 能量守恒：按质量流量加权混合比热，再由总焓守恒得混合总温
    cp_m = (qm_core_g * CP_GAS + qm_bp * CP_AIR) / qm_m
    t_m_t = (qm_core_g * CP_GAS * t_core_t + qm_bp * CP_AIR * t_bp_t) / (qm_m * cp_m)
    # 总温是「随流」的量，掺混前后总焓守恒，所以这里直接得到的是混合后的总温
    t_m = t_m_t - v_m * v_m / (2.0 * 1000.0 * cp_m)   # 动能在分母里要换成 kJ
    gamma_m = cp_m / (cp_m - R_KJ)

    if t_m <= 0:
        return {"可用": False, "p_m": p_m, "原因": "混合后静温非正"}

    # 掺混本身有总压损失（两股速度不同、掺混区有摩擦与涡流），取 0.98
    p_m_t = sigma_mix * p_m * (t_m_t / t_m) ** (gamma_m / (gamma_m - 1.0))

    # 热力学底线：绝热掺混必然有总压损失，混合后总压不能高于两股的
    # **质量流量加权平均总压**。
    #
    # 注意别用 min(两股总压) 当上限——那是个错误的直觉：内涵燃气 898 K、
    # 外涵空气 289 K，掺混后总温 381 K，同样的静压对应的总压自然比冷态外涵高，
    # 这不违反热力学。真正的损失判据是相对加权平均。
    p_weighted = (qm_core_g * p_core_t + qm_bp * p_bp_t) / (qm_core_g + qm_bp)
    if p_m_t >= p_weighted:
        return {"可用": False, "p_m": p_m,
                "原因": f"混合后总压 {p_m_t:.0f} 超过加权平均 {p_weighted:.0f}（违反热力学）"}

    return {
        "可用": True,
        "p_m": p_m,
        "qm_m": qm_m,
        "V_m": v_m,
        "T_m*": t_m_t,
        "T_m": t_m,
        "p_m*": p_m_t,
        "cp_m": cp_m,
        "gamma_m": gamma_m,
        "A_core": core["A"],
        "A_bp": bp["A"],
        "A_m": core["A"] + bp["A"],
        "总压损失": 1.0 - p_m_t / (p_core_t if p_core_t < p_bp_t else p_bp_t),
    }


def pm_range(qm_core_g: float, p_core_t: float, qm_bp: float, p_bp_t: float,
             n: int = 60) -> list:
    """混合室压力的可行区间

    下限：两股都不壅塞（p_m ≥ max(p*/π_cr)）；上限：不超过两股中较低的总压。
    """
    lo = max(p_core_t / gasdynamics.critical_pressure_ratio(1.33),
             p_bp_t / gasdynamics.critical_pressure_ratio(1.40))
    hi = 0.95 * min(p_core_t, p_bp_t)
    if hi <= lo:
        return []
    return [lo + (hi - lo) * i / (n - 1) for i in range(n)]


def mixed_thrust(qm_core_g: float, t_core_t: float, p_core_t: float,
                 qm_bp: float, t_bp_t: float, p_bp_t: float,
                 p_m: float, pa: float, qm_in: float, v0: float,
                 sigma_e: float = 0.98, sigma_mix: float = 0.98) -> dict | None:
    """混合排气整条链：掺混 → 出口喷管 → 推力

    qm_in : 进入发动机的空气流量（用来扣进口动量）
    """
    m = mix(qm_core_g, t_core_t, p_core_t, qm_bp, t_bp_t, p_bp_t, p_m, pa,
            sigma_mix=sigma_mix)
    if not m["可用"]:
        return None

    noz = nozzle.exit_flow(m["p_m*"], m["T_m*"], pa, m["gamma_m"], sigma_e)
    a_e = nozzle.area_from_flow(m["qm_m"], noz)
    f = m["qm_m"] * noz["V"] + (noz["p"] - pa) * a_e - qm_in * v0
    return {"混合": m, "喷管": noz, "A_e": a_e, "F": f}


def best_mixed_thrust(qm_core_g: float, t_core_t: float, p_core_t: float,
                      qm_bp: float, t_bp_t: float, p_bp_t: float,
                      pa: float, qm_in: float, v0: float,
                      sigma_e: float = 0.98, sigma_mix: float = 0.98,
                      n: int = 60) -> dict:
    """在可行区间里扫混合室压力，取推力最大的那个

    真实发动机的混合室压力由外涵喷口面积（面积可调）来维持，设计时就是选让
    总推力最大的工况点——所以这里扫描取优，而不是随便取一个数。
    """
    cands = pm_range(qm_core_g, p_core_t, qm_bp, p_bp_t, n)
    best = None
    for p_m in cands:
        r = mixed_thrust(qm_core_g, t_core_t, p_core_t, qm_bp, t_bp_t, p_bp_t,
                         p_m, pa, qm_in, v0, sigma_e, sigma_mix)
        if r is None:
            continue
        if best is None or r["F"] > best["F"]:
            best = r
    if best is None:
        raise RuntimeError(
            "等压混合模型无可行解：外涵总压太低，掺混前必须先大幅降压，"
            "而核心侧总压高，混合室压力同时低于两者时核心流已经壅塞。"
            "本模型是简单等压混合室，不适用于小涵道比构型——"
            "真实的小涵道比发动机用的是带混合器的强迫掺混，不是等压掺混。")
    return best


if __name__ == "__main__":
    # 拿设计点的数手工试一把
    r = best_mixed_thrust(
        qm_core_g=103.2, t_core_t=897.8, p_core_t=82629.7,
        qm_bp=668.0, t_bp_t=288.83, p_bp_t=52998.0,
        pa=21514.8, qm_in=768.0, v0=236.0)
    print(f"最优混合室压力 p_m = {r['混合']['p_m']:.0f} Pa")
    print(f"混合后  ṁ = {r['混合']['qm_m']:.1f} kg/s  T* = {r['混合']['T_m*']:.1f} K"
          f"  p* = {r['混合']['p_m*']:.0f} Pa  γ = {r['混合']['gamma_m']:.4f}")
    print(f"出口    V = {r['喷管']['V']:.1f} m/s  A = {r['A_e']:.4f} m²"
          f"  壅塞 = {r['喷管']['壅塞']}")
    print(f"总推力  F = {r['F'] / 1000:.2f} kN")
