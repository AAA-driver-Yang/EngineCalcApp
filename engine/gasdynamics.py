"""一维等熵气动函数（教材 11.31~11.33 式）

喷管计算全靠这几个函数。这里的推导比教材写得细一点，因为教材是直接给结果
（比如「V5 = 18.1·√T5*」这种经验常数），我们把 18.1 是从哪来的还原出来，
这样换 γ 或者换 R 都不会错。

λ 是「速度系数」= V / a_cr，a_cr 是临界声速。
滞留（λ=1）时 M=1，这是喷管壅塞的判据。
"""

import math

from . import gases


def beta_cr(gamma: float = gases.GAMMA_GAS) -> float:
    """临界压比 β_cr = (p/p*)_临界 = (2/(γ+1))^(γ/(γ−1))

    γ = 1.4  → 0.5283（空气）
    γ = 1.33 → 0.5404（燃气，教材 11.2 用的就是这个数）
    喷管落压比 p5*/pa 大于 1/β_cr 就壅塞。
    """
    return (2.0 / (gamma + 1.0)) ** (gamma / (gamma - 1.0))


def critical_pressure_ratio(gamma: float = gases.GAMMA_GAS) -> float:
    """临界落压比 π_cr = 1/β_cr，教材 11.2 取 1.85（γ'=1.33 时精确值 1.8505）"""
    return 1.0 / beta_cr(gamma)


def k_flow(gamma: float = gases.GAMMA_GAS, r: float = gases.R) -> float:
    """流量系数 K，把「流量 = K·A·q(λ)·p*/√T*」里的常数打包

        K = sqrt(γ/R)·(2/(γ+1))^((γ+1)/(2(γ−1)))

    γ'=1.33、R=287 时 K = 0.0397（教材 11.2 用的数）
    """
    return math.sqrt(gamma / r) * (2.0 / (gamma + 1.0)) ** (
        (gamma + 1.0) / (2.0 * (gamma - 1.0))
    )


def q_lambda(lam: float, gamma: float = gases.GAMMA_GAS) -> float:
    """密流函数 q(λ)，λ=1 时 q=1（这是归一化的定义）

    含义：实际密流 / 临界密流。所以 q(λ) ≤ 1，等于 1 就是壅塞。
    用途：由流量反算喷管面积 A = qm·√T*/(K·p*·q(λ))
    """
    a = (gamma + 1.0) / 2.0
    b = (gamma - 1.0) / (gamma + 1.0)
    return a ** (1.0 / (gamma - 1.0)) * lam * (1.0 - b * lam * lam) ** (1.0 / (gamma - 1.0))


def f_lambda(lam: float, gamma: float = gases.GAMMA_GAS) -> float:
    """冲量函数 f(λ) = (1 + γM²)·p/p*，λ=1 时 γ=1.33 给出 1.2591（教材 11.2 用的数）

    用途：推力写成「A·p*·[f(λ) − pa/p*]」的形式时要用它。
    我们在代码里主用动量+压力形式算推力，这个函数用来交叉验证，两种算法必须一致。
    """
    m2 = 2.0 * lam * lam / ((gamma + 1.0) - (gamma - 1.0) * lam * lam)
    p_ratio = (1.0 - (gamma - 1.0) / (gamma + 1.0) * lam * lam) ** (gamma / (gamma - 1.0))
    return (1.0 + gamma * m2) * p_ratio


def lambda_from_q(q_target: float, gamma: float = gases.GAMMA_GAS) -> float:
    """由 q(λ) 反解 λ（q 随 λ 单调增，二分即可）

    场景：亚临界喷管已经定了出口静压，由 p/p* 或流量条件反算 λ。
    """
    lo, hi = 1e-9, 1.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if q_lambda(mid, gamma) < q_target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def critical_speed(t_star: float, gamma: float = gases.GAMMA_GAS, r: float = gases.R) -> float:
    """临界声速 a_cr = sqrt(2γRT*/(γ+1))

    由它得到 V = λ·a_cr。壅塞时 λ=1，V5 = a_cr —— 教材里 V5 = 18.1·√T5* 的
    那个 18.1 就是这个式子在 γ'=1.33、R=287 时的系数：
        sqrt(2·1.33·287/2.33) = sqrt(327.6) ≈ 18.10
    """
    return math.sqrt(2.0 * gamma * r * t_star / (gamma + 1.0))
