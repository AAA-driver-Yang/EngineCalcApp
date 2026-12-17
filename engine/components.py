"""部件特性曲线：把「压比」从自由参数变成「转速的函数」

## 为什么要这个模块

原来的非设计点模型里，风扇、增压级、高压压气机的增压比是**常数**（1.70/1.70/14.53），
只有涡轮前温度 T45 可以变。这带来一个死结：地面静止时外涵落压比只有 1.70，
达不到临界 1.89，从「壅塞」滑到「亚临界」，流量-压力关系整套换掉，
固定面积下方程组无解——整片低空慢速区算不出来。

真实发动机不是这样工作的。慢车时**压比会跟着转速一起掉**：
70% 转速时风扇压比只剩设计值的一半到六成，50% 转速时压比几乎就是 1。
把这条关系接进模型，低空工况自然就有解了。

## 两条关系（工作线形式）

不建完整的「压比-流量图」（那需要真实的台架数据，课设拿不到），
只建工作线——一个换算转速对应一组（压比, 换算流量）：

1. **压比线**：`π = 1 + (π_d − 1)·ψ(nc)·nc²`
   其中 `ψ(nc)` 是压比系数：`nc<1` 时 `1 − 0.62(1−nc)²`，超转段给一点正斜率
2. **流量线**：换算流量系数 `ṁ√θ/δ` 与设计值之比 `= nc^0.8`

两式在 `nc = 1` 时严格回到设计值，这是硬要求——否则把特性线接进求解器后，
设计点会自己漂走，回代检验立刻失败。

## 和 JetForge 的关系

形态照搬 `KSP/Source/Core/FanMap.cs`，参数做了调整：
JetForge 的 ψ 二次项系数 0.62 是给风扇调的，高压压气机的特性更「陡」一些
（同样掉到 70% 转速，HPC 的压比掉得更多），所以这里按部件类型分开给系数。

## 站位约定

本模块只管「部件自身」的换算关系，不碰发动机站位，所以没有站位编号问题。
"""

import math

# 各部件的压比曲线形状系数 k（π ∝ 1 + (π_d−1)·(1 − k(1−nc)²)·nc²）
#
# - 风扇/增压级：流量大、级数少、叶尖切线速度是硬约束，低转速段压比掉得慢
# - 高压压气机：级数多、压比高，低转速时前面几级先失速，整机压比掉得快
K_FAN = 0.62
K_BOOSTER = 0.62
K_HPC = 0.80

# 效率曲线的下降系数（η/η_d = 1 − a(1−nc)²）
A_ETA_SUB = 0.20     # 转速低于设计值
A_ETA_SUPER = 0.35   # 超转段，效率掉得更快


def psi_ratio(nc: float, k: float = K_FAN) -> float:
    """工作线压比系数 ψ(nc)/ψ(1)

    nc = 1 时严格返回 1.0（设计点自洽的根基）。
    """
    if nc <= 0.0:
        return 0.0
    if nc < 1.0:
        r = 1.0 - k * (1.0 - nc) ** 2
        return max(r, 0.02)
    up = 1.0 + 0.05 * (nc - 1.0)
    return min(up, 1.25)


def pr_from_speed(pr_design: float, nc: float, k: float = K_FAN) -> float:
    """由换算转速求增压比：π = 1 + (π_d − 1)·ψ(nc)·nc²

    这是整套特性线里最关键的一条：把压比和转速绑在一起。
    """
    if pr_design <= 1.0:
        return 1.0
    pr = 1.0 + (pr_design - 1.0) * psi_ratio(nc, k) * nc * nc
    return max(pr, 1.0)


def speed_from_pr(pr_design: float, pr: float, k: float = K_FAN) -> float:
    """由增压比反查换算转速（沿工作线单调，所以直接二分）

    `pr_from_speed` 在 nc∈(0, 1.25) 上单调递增，可以安全二分。
    """
    if pr_design <= 1.0001:
        return 1.0
    if pr <= 1.0:
        return 0.05
    if pr >= pr_design:
        return 1.0
    lo, hi = 0.05, 1.0
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if pr_from_speed(pr_design, mid, k) < pr:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def flow_frac(nc: float) -> float:
    """沿工作线的换算流量系数（相对设计点）= nc^0.8

    指数取 0.8 而不是 1：真机风扇低速端流量掉得比转速慢。
    """
    if nc <= 0.0:
        return 0.0
    return max(min(nc ** 0.80, 1.15), 0.02)


def eta_ratio(nc: float) -> float:
    """效率相对设计值：η/η_d = 1 − a(1−nc)²

    设计点严格为 1；转速掉到 50% 时效率降约 5%（0.20×0.25）。
    超转段掉得更快（0.35 系数）。
    """
    if nc <= 0.0:
        return 0.3
    if nc < 1.0:
        return max(1.0 - A_ETA_SUB * (1.0 - nc) ** 2, 0.30)
    return max(1.0 - A_ETA_SUPER * (nc - 1.0) ** 2, 0.30)


# ------------------------------------------------------- 风扇节流（二维特性）
#
# 上面 pr_from_speed / flow_frac 画的是一条「工作线」：一个转速对应一个点。
# 但真实风扇特性是一族曲线——同一转速下，流量小则压比高（靠近喘振边界），
# 流量大到堵塞点则压比最低。
#
# Kurzke 的 TurboExpo 2025 教程第 82 页说得很直接：大涵道比涡扇的风扇工作线
# **由外涵喷口的流通特性决定**，而不是由风扇自身的堵塞线决定。
# 所以流量必须留一维自由度；否则「堵塞线」会把转速和流量一对一锁死，
# 方程数比未知数多一条，低空整片无解。

FAN_THROTTLE_GAIN = 0.40


def fan_pi_throttled(pr_design: float, nc: float, phi: float,
                     k: float = K_FAN, gain: float = FAN_THROTTLE_GAIN) -> float:
    """给定转速和流量比求风扇压比

    phi = 实际换算流量 / 该转速下的堵塞换算流量。
    phi = 1 时严格回到工作线值（设计点自洽的根基），phi < 1 时压比升高。
    """
    pr = pr_from_speed(pr_design, nc, k)
    if phi >= 1.0:
        return pr
    return pr * (1.0 + gain * (1.0 - max(phi, 0.0)))


def compressor_at_speed(comp: dict, nc: float) -> dict:
    """给一个压气机部件的设计点数据，返回该转速下的工作点

    comp 需要 "pi"（设计增压比）、"eta"（设计绝热效率）、"k"（曲线形状系数）。
    返回 {"pi", "eta", "flow_frac"}。
    """
    k = comp.get("k", K_FAN)
    return {
        "pi": pr_from_speed(comp["pi"], nc, k),
        "eta": comp["eta"] * eta_ratio(nc),
        "flow_frac": flow_frac(nc),
    }


# ---------------------------------------------------------------- 涡轮
#
# 涡轮的特性比压气机简单：导向器一旦壅塞，换算流量就钉死在临界值上，
# 与下游落压比无关。非设计点真正变的是**效率**和**落压比**。
#
# 落压比由功率平衡反解，不在本模块里；本模块只给效率随落压比的修正。

def turbine_eta_ratio(pi_t: float, pi_t_design: float) -> float:
    """涡轮效率随落压比的修正

    物理依据：落压比明显偏离设计值时（尤其偏小），攻角失配，
    流动分离加剧，效率下降。这里用一个对称的二次修正：
        η/η_d = 1 − 0.45·(ln(π/π_d))²
    设计点严格为 1；落压比翻倍或减半时效率降约 20%。
    """
    if pi_t <= 1.0 or pi_t_design <= 1.0:
        return 1.0
    r = math.log(pi_t / pi_t_design)
    return max(1.0 - 0.45 * r * r, 0.55)


# ---------------------------------------------------------------- 自检

def design_point_selfcheck() -> tuple[bool, str]:
    """设计点必须原样回到设计值，否则接进求解器后整机设计点会漂"""
    ok = True
    msgs = []
    for name, pr_d, k in (("风扇", 1.70, K_FAN), ("增压级", 1.70, K_BOOSTER),
                          ("HPC", 14.53, K_HPC)):
        pr = pr_from_speed(pr_d, 1.0, k)
        fr = flow_frac(1.0)
        er = eta_ratio(1.0)
        good = abs(pr - pr_d) < 1e-9 and abs(fr - 1.0) < 1e-9 and abs(er - 1.0) < 1e-9
        ok = ok and good
        msgs.append(f"{name} π={pr:.4f}(应{pr_d:.4f}) 流量{fr:.4f} 效率{er:.4f}")
    return ok, "｜".join(msgs)


if __name__ == "__main__":
    ok, msg = design_point_selfcheck()
    print("设计点自检:", "通过" if ok else "失败")
    print(" ", msg)
    print()
    print("转速  风扇π   HPCπ   流量系数  效率系数")
    for nc in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.05):
        print(f"{nc:4.2f}  {pr_from_speed(1.70, nc, K_FAN):6.3f}  "
              f"{pr_from_speed(14.53, nc, K_HPC):6.2f}  "
              f"{flow_frac(nc):8.3f}  {eta_ratio(nc):8.3f}")
