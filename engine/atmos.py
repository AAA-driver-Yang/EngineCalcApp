"""标准大气与来流总参数（教材 11.1~11.8 式）

本设计的两处易错点，都在这两个函数里：
1. 对流层/同温层的分界在 11 km。本课设 H = 11.34 km，
   已经过了分界线，必须走同温层公式，否则温度会算成 214 K 左右而不是 216.65 K。
2. Ma 换算总参数用的是 (1+0.2Ma²) 的 3.5 次方，指数是 (γ−1)/γ = 0.2857 的倒数，别记反。
"""

import math

from . import gases


def isa(h_km: float) -> tuple[float, float]:
    """国际标准大气（ISA）

    参数
        h_km : 几何高度，km
    返回
        (T0, p0) : 静温 K、静压 Pa

    教材 11.1、11.2 式：
        H <  11 km : T0 = 288.15 − 6.5·H          （对流层，温度线性下降）
                     p0 = 101 330·(1 − H/44.308)^5.2553
        H >= 11 km : T0 = 216.65                   （同温层，温度恒定）
                     p0 = 22 700·exp((11 − H)/6.338)
    """
    if h_km < 11.0:
        t0 = 288.15 - 6.5 * h_km
        # 标准海平面压力取 101 325 Pa（教材 11.2 用的就是这个数，
        # 写成 101 330 会让 p1*/p2* 差 5 Pa，虽然微小但 golden case 要对得上）
        p0 = 101_325.0 * (1.0 - h_km / 44.3308) ** 5.2559
    else:
        t0 = 216.65
        # 同温层起点用 ISA 标准值 22 632 Pa，不是教材四舍五入的 22 700。
        #
        # 为什么必须改：用 22 700 时，H=10.99 km 给 22 651.3 Pa、H=11.00 km 给
        # 22 700.0 Pa，两段在分界处**跳了 48.7 Pa**。本设计点 H=11.34 km 正好
        # 紧贴这条边界，高度特性曲线在 11 km 处会出现一个物理上不存在的凸起。
        # 22 632 是 ISA 在 11 km 的真实压力（教材写 0.227 是 0.22632 的四舍五入，
        # 相差 68 Pa = 0.3%）。
        p0 = 22_632.0 * math.exp((11.0 - h_km) / 6.338)
    return t0, p0


def total_from_static(t: float, p: float, mach: float) -> tuple[float, float]:
    """已知静温静压和马赫数，求总温总压（教材 11.5、11.6 式）

        T* = T·(1 + (γ−1)/2·Ma²)
        p* = p·(1 + (γ−1)/2·Ma²)^(γ/(γ−1))
    """
    tau = 1.0 + 0.5 * (gases.GAMMA_AIR - 1.0) * mach * mach
    return t * tau, p * tau ** (gases.GAMMA_AIR / (gases.GAMMA_AIR - 1.0))


def static_from_total(t_star: float, p_star: float, mach: float) -> tuple[float, float]:
    """总参数反算静参数，上面的逆运算"""
    tau = 1.0 + 0.5 * (gases.GAMMA_AIR - 1.0) * mach * mach
    return t_star / tau, p_star / tau ** (gases.GAMMA_AIR / (gases.GAMMA_AIR - 1.0))


def flight_speed(mach: float, t0: float) -> float:
    """飞行速度 V0 = Ma·a0，a0 = sqrt(γRT0)"""
    a0 = math.sqrt(gases.GAMMA_AIR * gases.R * t0)
    return mach * a0


def flight_conditions(h_km: float, mach: float) -> dict:
    """一次性给出设计点需要的全部来流条件，打包成字典方便打印和存档"""
    t0, p0 = isa(h_km)
    if mach > 0.0:
        t0t, p0t = total_from_static(t0, p0, mach)
    else:
        t0t, p0t = t0, p0
    return {
        "H": h_km,
        "Ma0": mach,
        "T0": t0,
        "p0": p0,
        "T0*": t0t,
        "p0*": p0t,
        "V0": flight_speed(mach, t0),
    }
