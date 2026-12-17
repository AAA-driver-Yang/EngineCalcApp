"""喷管通用计算（内涵/外涵/单轴涡喷都用它）

一次算清「给定总温总压和背压，出口速度和静压是多少，以及反推的喷口面积」。
壅塞与不壅塞两种工况都在这里处理，避免在每个发动机模型里各抄一遍。
"""

import math

from . import gasdynamics


def exit_flow(p_t: float, t_t: float, pa: float,
              gamma: float = 1.33, sigma: float = 1.0) -> dict:
    """计算喷管出口状态

    参数
    ----
    p_t, t_t : 喷管进口总压/总温
    pa       : 环境背压
    gamma    : 燃气段取 1.33，纯空气段取 1.4
    sigma    : 喷管总压恢复系数

    物理
    ----
    喷管里把可用压力能尽量转成速度：
      · 进口总压（扣除损失后）与背压之比大于临界压比 → 喷口达到声速，喉道壅塞，
        出口静压只能降到 β_cr·p*，剩下的压差无法再转成速度；
      · 否则出口静压等于背压，速度由压比反解。
    """
    p_tot = sigma * p_t          # 扣除总压损失后的喷管进口总压
    pi = p_tot / pa              # 可用落压比
    pi_cr = gasdynamics.critical_pressure_ratio(gamma)
    beta = gasdynamics.beta_cr(gamma)
    choked = pi > pi_cr

    if pi < 1.0:
        # 出口总压低于环境背压：气流根本流不出去（外界会倒灌）。
        #
        # 这里**故意不抛异常**。原因：Newton 迭代的中间步骤合法地会短暂越过这个边界，
        # 一抛异常整条线搜索就作废，求解器会在离真解还很远的地方反复放弃。
        # 改成返回一个「几乎流不动」的退化状态：速度≈0、流量函数压到很小，
        # 于是面积反算结果爆炸、残差被顶得很大，迭代会被自己的残差推回可行区。
        # 这是把硬边界换成软惩罚，比直接崩溃有用地多。
        return {
            "p*": p_tot, "T*": t_t,
            "p": p_tot, "V": 0.0, "λ": 0.0,
            "q(λ)": 1e-3,          # 压到很小 → 面积公式给出的流量极大 → 残差被撑大
            "K": gasdynamics.k_flow(gamma),
            "壅塞": False, "π_b": pi, "π_cr": pi_cr,
            "反向压差": True,
        }

    if choked:
        # 壅塞：出口 M=1，速度系数 λ=1，出口静压高于背压
        lam = 1.0
        p_exit = beta * p_tot
    else:
        # 亚临界：出口静压等于背压
        p_exit = pa
        b = (gamma - 1.0) / (gamma + 1.0)
        ratio = p_exit / p_tot
        # 数值保护：理论上 ratio ∈ [β_cr, 1)，留一点余量吸收迭代中的抖动
        ratio = min(max(ratio, 1e-9), 1.0 - 1e-12)
        lam = math.sqrt(max((1.0 - ratio ** ((gamma - 1.0) / gamma)) / b, 0.0))

    a_cr = gasdynamics.critical_speed(t_t, gamma)
    v_exit = lam * a_cr
    q_exit = gasdynamics.q_lambda(lam, gamma)
    k = gasdynamics.k_flow(gamma)

    return {
        "p*": p_tot,          # 扣除损失后的进口总压
        "T*": t_t,
        "p": p_exit,          # 出口静压
        "V": v_exit,          # 出口速度
        "λ": lam,
        "q(λ)": q_exit,
        "K": k,
        "壅塞": choked,
        "π_b": pi,
        "π_cr": pi_cr,
    }


def area_from_flow(qm: float, noz: dict) -> float:
    """由流量公式反算喷口面积 A = qm·√T* / (K·p*·q(λ))"""
    return qm * math.sqrt(noz["T*"]) / (noz["K"] * noz["p*"] * noz["q(λ)"])


def thrust_contribution(qm: float, noz: dict, pa: float, area: float,
                        v_inlet: float) -> float:
    """单股气流的推力贡献 = 动量项 + 压力项 − 进口动量

        F = qm·V9 + (p9 − pa)·A9 − qm·V0

    压力项这一项绝不能漏：超临界喷管上它占推力的 5%~10%，
    漏掉会让单位推力系统性偏低。
    """
    return qm * noz["V"] + (noz["p"] - pa) * area - qm * v_inlet
