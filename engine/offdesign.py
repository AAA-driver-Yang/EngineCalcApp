"""非设计点求解器（速度特性 / 高度特性 / 节流特性的计算核）

============================================================
为什么必须自己搭
============================================================
教材第 11 章只有设计点热力计算，讲到非设计点时只有一句「热力计算以确定非设计点
的性能」，没有任何方法。所以这套模型是本课设自己建立的，**假设必须写进报告**。

============================================================
物理模型（三条核心假设）
============================================================
1. **几何不可调**：所有喷口面积（内涵 A9、外涵 A19）和涡轮导向器面积固定，
   等于设计点算出来的值。这条最硬——发动机一旦造出来，喉道面积就不变了。

2. **涡轮导向器始终壅塞**：涡轮进口落压比在全工作范围内都远大于临界压比，
   所以通过涡轮的换算流量是常数：
       qm_core·√T4a / p45 = K_hpt = 设计点值
   这是把核心机流量锁死在设计点的物理根据。

3. **压气机工作在堵塞线附近**：把真实特性图压缩成两条幂律：
       π(N̄) = π_d · N̄^m          （增压比随换算转速的幂律）
       η(N̄) = η_d · [1 − c(N̄−1)²]（效率随偏离设计点的二次衰减）
   其中 N̄ = 换算转速 / 设计点换算转速。m 的取值按真实部件特性校准：
   - 风扇（含增压级）：m≈1.0。CFM56 风扇 N1 从 100% 掉到 70%，压比 1.6→1.15，
     ln(1.15/1.6)/ln(0.7)=0.93，所以取 1.0。
   - 高压压气机：m≈3.5。N̄ 从 1.0 掉到 0.9，压比 12→8，
     ln(8/12)/ln(0.9)=3.85，取 3.5 偏保守。
   这是本模型最大的简化，报告里要明说是「工程近似」而不是真实特性图。

============================================================
未知量与方程的闭合
============================================================
给定：飞行条件 (H, Ma0) + 控制量（燃烧室出口总温 T45*，即「油门」）
未知：x = (N̄_LP, N̄_HP, B)

残差：
  R1  风扇堵塞线：ṁ_corr,fan(N̄_LP) = (qm_core + qm_bp)·√T2*/p2*
  R2  涡轮导向器壅塞：qm_4a·√T4a/p45 = K_hpt
  R3  涵道比定义：B·qm_core = qm_bp

其中 qm_core 由「内涵喷口面积不变」显式算出，qm_bp 由「外涵喷口面积不变」显式算出。
三个未知、三个残差，用数值雅可比的 Newton 法解。

为什么用 T45 当控制量而不是转速：这就是任务书说的「简单模式」——把油门直接对应到
涡轮前温度，节流特性扫 T45 就行了，不用建燃油控制系统。
"""

import math

from . import atmos, components, enthalpy, gases, gasdynamics, nozzle


class CompChar:
    """压气机特性：增压比与效率都随换算转速变化

    用的是 engine.components 的**工作线**形式
        π = 1 + (π_d − 1)·ψ(nc)·nc²
    而不是原来的幂律 π = π_d·nc^m。

    为什么换：幂律在低转速端给出 π→0 的不物理结果；工作线形式在 nc→0 时 π→1，
    符合「慢车时压气机几乎不增压」的物理事实。低空慢速工况之所以能算出来，靠的就是这条。

    nc = 1 时严格回到设计压比，回代检验才过得了。
    """

    __slots__ = ("pi_d", "k", "eta_d")

    def __init__(self, pi_d: float, k: float, eta_d: float):
        self.pi_d = pi_d        # 设计点增压比
        self.k = k              # 压比曲线形状系数（见 components.K_FAN / K_HPC）
        self.eta_d = eta_d      # 设计点等熵效率

    def pi(self, nbar: float) -> float:
        return components.pr_from_speed(self.pi_d, nbar, self.k)

    def eta(self, nbar: float) -> float:
        return max(self.eta_d * components.eta_ratio(nbar), 0.30)


def default_char(design: dict) -> dict:
    """从设计点配置里建部件特性 —— 设计点的压比和效率必须原样继承

    这一步很关键：非设计点在 N̄=1 时必须严格复现设计点。如果这里硬编码
    一组「大概差不多」的效率，回代设计点会差 8 K 温度，整套解都飘掉。
    """
    c = design["输入"]
    return {
        "fan": CompChar(c["pi_fan"], components.K_FAN, c["eta_fan"]),
        "bp": CompChar(c["pi_bp"], components.K_BOOSTER, c["eta_bp"]),
        "hpc": CompChar(c["pi_hpc"], components.K_HPC, c["eta_hpc"]),
    }


def _anchors(d: dict) -> dict:
    """从设计点结果里提取固定几何常数 —— 这些是非设计点的「身份」"""
    c = d["输入"]
    st = d["站位"]
    qm_core = c["qm"]
    b_d = d["性能"]["涵道比"]
    qm_bp = b_d * qm_core
    f_d = d["性能"]["f"]
    d1 = c["delta1"]
    d2 = c["delta2"]

    # 风扇进口换算流量常数
    t2 = st["2"]["T*"]
    p2 = st["2"]["p*"]
    mcorr_fan_d = (qm_core + qm_bp) * math.sqrt(t2) / p2

    # 涡轮导向器壅塞常数（流过 4a 的是燃气 + 掺混进去的冷却空气）
    beta = c["beta_bleed"]
    cf = 1.0 - beta - d1 - d2
    frac_4a_d = cf * (1.0 + f_d) + d1
    qm_4a_d = qm_core * frac_4a_d
    t4a = st["4a"]["T*"]
    p45 = st["45"]["p*"]
    k_hpt = qm_4a_d * math.sqrt(t4a) / p45

    return {
        "a9": d["喷管"]["内涵喷口面积"],
        "a19": d["喷管"]["外涵喷口面积"],
        "qm_core_d": qm_core,
        "b_d": b_d,
        "mcorr_fan_d": mcorr_fan_d,
        # 设计点高压涡轮落压比：Kurzke 教程第 60 页指出，只要喷管喉道壅塞，
        # 涡轮落压比就基本不变，非设计点可以直接沿用设计值。
        "pi_hpt_d": d["性能"]["π_HPT"],
        "k_hpt": k_hpt,
        "d1": d1,
        "d2": d2,
        "t45_d": c["T45"],
    }


def _qm_from_nozzle(area: float, p_t: float, t_t: float, pa: float, gamma: float,
                    sigma: float = 1.0) -> float:
    """由「喷口面积固定」反算能通过的流量（喷管自身的壅塞/亚临界处理交给 nozzle 模块）"""
    nz = nozzle.exit_flow(p_t, t_t, pa, gamma, sigma)
    # 面积固定时：qm = A·K·p*·q(λ)/√T*
    return area * nz["K"] * nz["p*"] * nz["q(λ)"] / math.sqrt(nz["T*"])


def _summ(tags: list) -> str:
    """把失败标签汇总成「原因×次数」，方便一眼看出卡在哪一步"""
    from collections import Counter
    if not tags:
        return "无记录"
    c = Counter(t.split("@")[0] for t in tags)
    return "、".join(f"{k}×{v}" for k, v in c.most_common())


def solve(design: dict, H: float, Ma0: float, t45: float,
          char: dict | None = None, maxit: int = 60, tol: float = 1e-9,
          debug: bool = False, x0: list | None = None,
          free_bp_area: bool = False,
          fixed_bpr: bool = False) -> dict:
    """给定飞行条件和 T45*，解出非设计点工作状态

    返回 dict 含站位参数、性能、以及解出的换算转速和涵道比。
    """
    c = design["输入"]
    ch = default_char(design)
    if char:
        ch.update(char)
    a = _anchors(design)
    free_bp = bool(free_bp_area)
    g_gas, g_air = gases.GAMMA_GAS, gases.GAMMA_AIR
    cp_g, cp_a = gases.CP_GAS, gases.CP_AIR

    fl = atmos.flight_conditions(H, Ma0)
    t0, p0, t0t, p0t, v0 = fl["T0"], fl["p0"], fl["T0*"], fl["p0*"], fl["V0"]

    # 进气道：Ma<=1 时总温不变，只损失总压（与设计点同一套处理）
    t2 = t0t
    p2 = c["sigma_in"] * p0t
    pa = p0

    def thermo(x):
        """给定 (N̄_LP, N̄_HP, B, φ)，把整台机器的站位参数全部算出来

        φ 是风扇流量比 = 实际换算流量 / 该转速下的堵塞换算流量。
        """
        n_lp, n_hp, b, phi = x
        if n_lp <= 0 or n_hp <= 0 or b < 0:
            raise ValueError("非法工作点")

        # ---------------------------------------------------- 风扇（含增压级）
        # 风扇压比现在是（转速, 流量比）的二维函数：
        # 同一转速下流量小则压比高。phi=1 时退回工作线值。
        pi_fan = components.fan_pi_throttled(c["pi_fan"], n_lp, phi)
        eta_fan = ch["fan"].eta(n_lp)
        t22 = t2 * (1.0 + (pi_fan ** ((g_air - 1.0) / g_air) - 1.0) / eta_fan)
        p22 = pi_fan * p2
        # 外涵道有总压损失 σ_bypass，别漏——漏了外涵流量会多 2%（681 vs 668）
        p13, t13 = c["sigma_bypass"] * p22, t22
        w_fan = cp_a * (t22 - t2)               # 单位内涵流量比功

        pi_bp = ch["bp"].pi(n_lp)
        eta_bp = ch["bp"].eta(n_lp)
        t3 = t22 * (1.0 + (pi_bp ** ((g_air - 1.0) / g_air) - 1.0) / eta_bp)
        p3 = pi_bp * p22
        w_bp = cp_a * (t3 - t22)

        # ---------------------------------------------------- 高压压气机
        pi_hpc = ch["hpc"].pi(n_hp)
        eta_hpc = ch["hpc"].eta(n_hp)
        t4 = t3 * (1.0 + (pi_hpc ** ((g_air - 1.0) / g_air) - 1.0) / eta_hpc)
        p4 = pi_hpc * p3
        w_hpc = cp_a * (t4 - t3)

        # ---------------------------------------------------- 燃烧室
        p45 = c["sigma_b"] * p4
        # 必须与设计点同一口径（查表法）。这里若还用等价比热简式，
        # 回代设计点会差 0.2%（f 差 2%），四条回归测试就会失败——
        # 那正是「同一个物理量用两套算法」的典型症状。
        f = enthalpy.air_fuel_ratio(t4, t45, c["eta_b"], gases.HU)

        # ---------------------------------------------------- 高压涡轮
        # 注意：δ1/δ2/β 是「总内涵流量」的份额（与设计点同一套口径），
        # 所以真正进燃烧室的只有 core_frac 那一部分。这里如果把手误成
        # 「相对燃烧室流量」，整套掺混温度都会算错。
        d1, d2 = a["d1"], a["d2"]
        cf = 1.0 - c["beta_bleed"] - d1 - d2
        frac_4a = cf * (1.0 + f) + d1
        t4a = (cf * (1.0 + f) * cp_g * t45 + d1 * cp_a * t4) / (cp_g * frac_4a)
        # 温降不再由「压气机功 ÷ 涡轮流量」反算——那样等于把功率平衡当恒等式消费掉，
        # 少一条方程，方程组就欠定了。改成按设计落压比算温降（Kurzke 教程第 60 页：
        # 喷管壅塞时涡轮落压比基本不变），把「高压轴功率平衡」留成一条独立残差，
        # 由高压转速 n_hp 去满足。
        pi_hpt = a["pi_hpt_d"]
        d_t_hpt = t4a * (1.0 - pi_hpt ** (-(g_gas - 1.0) / g_gas)) * c["eta_HPT"]
        t5 = t4a - d_t_hpt
        if t5 <= 0:
            raise ValueError("高压涡轮温降过大")
        w_hpt = cp_g * frac_4a * d_t_hpt * c["eta_mhp"]
        p5 = p45 / pi_hpt

        # ---------------------------------------------------- 低压涡轮
        frac_4c = cf * (1.0 + f) + d1 + d2
        t4c = (frac_4a * cp_g * t5 + d2 * cp_a * t4) / (cp_g * frac_4c)
        # 低压轴要拖：风扇（全部流量）+ 增压级（内涵）+ 附件功率提取
        w_lp = w_fan * (1.0 + b) + w_bp + c["ct0"] / c["eta_mlp"]
        # 注意：这里除以的是「机械效率」η_mlp，不是涡轮等熵效率 η_LPT。
        # 机械效率损失要求更大的温降才能交出同样多的轴功；等熵效率只进落压比。
        d_t_lpt = w_lp / (cp_g * frac_4c * c["eta_mlp"])
        t6 = t4c - d_t_lpt
        base_l = 1.0 - d_t_lpt / (t4c * c["eta_LPT"])
        if base_l <= 0:
            raise ValueError("低压涡轮落压比无解")
        pi_lpt = base_l ** (-g_gas / (g_gas - 1.0))
        p6 = p5 / pi_lpt

        return dict(n_lp=n_lp, n_hp=n_hp, b=b, pi_fan=pi_fan, pi_bp=pi_bp,
                    pi_hpc=pi_hpc, t2=t2, p2=p2, t13=t13, p13=p13, t22=t22,
                    t3=t3, p3=p3, t4=t4, p4=p4, t45=t45, p45=p45, f=f,
                    t4a=t4a, t5=t5, p5=p5, t4c=t4c, t6=t6, p6=p6,
                    frac_4a=frac_4a, frac_4c=frac_4c, cf=cf,
                    w_fan=w_fan, w_bp=w_bp, w_hpc=w_hpc, w_hpt=w_hpt)

    def residual(x):
        """三个残差，见模块头注释"""
        n_lp, n_hp, b, phi = x
        s = thermo(x)

        # 内涵喷口面积固定 → 反算内涵「排气」流量，再除以 frac_4c 折回核心空气流量。
        # 这里差一个 frac_4c 是很容易踩的坑：喷管里流的是 qm·frac_4c（燃气+冷却掺混），
        # 不是 qm。漏了会少约 19%，回代设计点时 N̄ 会偏到 1.13。
        qm_4c = _qm_from_nozzle(a["a9"], s["p6"], s["t6"], pa, g_gas, c["sigma_e_core"])
        qm_core = qm_4c / s["frac_4c"]

        if free_bp:
            # 【实验性，未采用】外涵喷口面积可调，闭合条件取「两股排气速度匹配」。
            #
            # 试过两种闭合，都不成立，留着是为了别再重复走一遍：
            # ① 速度匹配 V₁₉ = V₉：外涵总压受风扇压比限制，V₁₉ 的物理上限
            #    (完全膨胀) 只有约 320 m/s，而内涵壅塞时 V₉ 恒为 542 m/s，
            #    这个等式永远差 200 m/s，全包线无解。
            # ② 喷口恰好临界 p₁₃ = π_cr·p₀：设计点外涵本来是壅塞的
            #    (π_b=2.46 > π_cr=1.893)，把它拉回临界就把设计点判成违法。
            #
            # 根子在于壅塞是「大于等于」不是等式，拿它当闭合方程本来就闭合不了。
            # 要真正填满包线得同时放开内涵、外涵两个喷口面积，那会让方程组欠定，
            # 必须再补一条控制规律——超出本课设范围。
            qm_bp = b * qm_core
            nz_c = nozzle.exit_flow(s["p6"], s["t6"], pa, g_gas, c["sigma_e_core"])
            nz_b = nozzle.exit_flow(s["p13"], s["t13"], pa, g_air, 1.0)
            r3 = (nz_b["V"] - nz_c["V"]) / max(nz_c["V"], 1.0)
        elif fixed_bpr:
            # JetForge 固定涵道比口径：
            # 涵道比锁定设计值，外涵喷口面积不再参与闭合，退化成导出量。
            #
            # 代价是「外涵喷口面积守恒」这条约束被放弃——物理上等价于外涵喷口面积
            # 随工况自动适配（真实大涵道比发动机的可调喷口就是这么干的）。
            # 换来的是全包线连续可解：低空不再因为固定面积放不下 4.7 倍密度的流量而无解。
            # 用这个模式算出来的点，图上必须标明「B 锁定」，不能和定几何点混为一谈。
            qm_bp = a["b_d"] * qm_core
            r3 = (b - a["b_d"]) / a["b_d"]
        else:
            # 外涵喷口面积固定 → 反算外涵流量
            qm_bp = _qm_from_nozzle(a["a19"], s["p13"], s["t13"], pa, g_air)
            # R3 涵道比定义
            r3 = (b * qm_core - qm_bp) / max(qm_bp, 1e-9)

        # R1 风扇流量比的自洽：填入的 phi 必须等于「实际换算流量 / 该转速下的堵塞换算流量」
        #
        # 老版本这里写的是「堵塞线」约束，硬性要求风扇永远在堵塞点上，
        # 等于把转速和流量一对一锁死，结果四条约束配三个未知数，超定，
        # 低空整片无解。现在把 phi 提成独立未知数，流量交给两个喷口去决定，
        # 风扇自己只负责「在同一转速下，流量越少压比越高」（见 components.fan_pi_throttled）。
        mcorr_here = (qm_core + qm_bp) * math.sqrt(s["t2"]) / s["p2"]
        mcorr_max = a["mcorr_fan_d"] * components.flow_frac(n_lp)
        r1 = phi - mcorr_here / max(mcorr_max, 1e-12)

        # R2 涡轮导向器壅塞
        qm_4a = qm_core * s["frac_4a"]
        r2 = (qm_4a * math.sqrt(s["t4a"]) / s["p45"] - a["k_hpt"]) / a["k_hpt"]

        # R4 高压轴功率平衡：涡轮拿出来的功要等于压气机要的功
        r4 = (s["w_hpt"] - s["w_hpc"]) / max(abs(s["w_hpc"]), 1.0)

        return [r1, r2, r3, r4], s, qm_core, qm_bp

    # ------------------------------------------------------------ Newton 迭代
    def safe_residual(x):
        """残差的安全版本：非物理工作点返回 None，而不是抛异常把整个求解打断

        低油门时很容易出现「涡轮温降大于可用温升」之类的非法状态，
        Newton 迭代途中踩到一次就崩，所以必须把这类非法点变成「不可接受的一步」，
        让回溯线搜索自己退回来。
        """
        try:
            r, s_, qc, qb = residual(x)
        except (ValueError, ZeroDivisionError, OverflowError) as exc:
            # 记下最后一次非法原因：解不出来时把它打进错误消息，
            # 否则「试了 13 个起点都失败」这种报错完全没法定位
            import traceback as _tb
            _line = _tb.format_exc().strip().splitlines()
            _diag["why"] = f"{type(exc).__name__}: {exc} @ {_line[-3].strip() if len(_line) > 2 else '?'}"
            return None
        if any(math.isnan(v) or math.isinf(v) for v in r):
            _diag["why"] = f"残差非有限 {r}"
            return None
        return r, s_, qc, qb

    _diag: dict = {}

    # ---- 多起点 Newton ----
    scale = [0.01, 0.01, 0.01, 0.02]   # 有限差分步长

    def _newton(x_start):
        """从 x_start 出发跑一次 Newton + 回溯线搜索

        成功返回 (x, r)，走不通返回 None。
        这里刻意不抛异常：外层要拿它当「多起点重试」里的一次尝试，
        抛异常会把整条重试链打断——这正是 T45=1400 K 之前单点失败的原因。
        """
        res = safe_residual(x_start)
        if res is None:
            _diag.setdefault("tag", []).append("start-invalid")
            return None
        x, r = list(x_start), res[0]
        norm = max(abs(v) for v in r)
        for _ in range(maxit):
            if norm < tol:
                return x, r
            # 数值雅可比
            nvar = len(x)
            jac = [[0.0] * nvar for _ in range(nvar)]
            for j in range(nvar):
                xp = list(x)
                xp[j] += scale[j]
                cand = safe_residual(xp)
                if cand is None:
                    _diag.setdefault("tag", []).append("jac-invalid")
                    return None
                for i in range(nvar):
                    jac[i][j] = (cand[0][i] - r[i]) / scale[j]
            dx = _solve_n(jac, [-v for v in r])
            if dx is None:
                _diag.setdefault("tag", []).append("singular")
                return None
            # 回溯线搜索：只接受让残差范数真正下降的步长
            lam = min(1.0, 0.2 / max(abs(v) for v in dx))
            improved = False
            for _ in range(40):
                xt = [x[i] + lam * dx[i] for i in range(nvar)]
                cand = safe_residual(xt)
                if cand is not None:
                    n2 = max(abs(v) for v in cand[0])
                    if n2 < norm * (1.0 - 1e-6):
                        x, r, norm = xt, cand[0], n2
                        improved = True
                        break
                lam *= 0.5
            if not improved:
                _diag.setdefault("tag", []).append(f"no-descent@{norm:.2e}")
                return None
        _diag.setdefault("tag", []).append(f"maxit@{norm:.2e}")
        return None

    # 候选起点：热启动 x0 → 设计点 → 粗网格里残差最小的若干个点
    # 为什么要多起点：(N̄_LP, N̄_HP)=(1,1) 在大幅度降油门时已经物理上不成立
    # （涡轮拿不出设计点那么多功），而且残差曲面在低转速区分叉严重，
    # 单起点 Newton 很容易卡在无下降方向上。
    starts: list[list[float]] = []
    if x0 is not None:
        starts.append(list(x0))
    starts.append([1.0, 1.0, a["b_d"], 1.0])
    grid = []
    # 起点网格必须覆盖到足够低的转速。
    # 低空时空气密度比设计高度大得多，同一套固定几何要流过同样的换算流量，
    # 物理转速必须掉得更狠——H=0 时平衡点在 n_lp≈0.5 附近，
    # 起点只铺到 0.58 的话，Newton 从上面下来会在残差陡壁处卡死。
    for n_lp in (1.0, 0.94, 0.88, 0.82, 0.76, 0.70, 0.64, 0.58, 0.52, 0.46, 0.40):
        for n_hp in (1.0, 0.96, 0.92, 0.88, 0.84, 0.78, 0.72, 0.66, 0.60):
            for bb in (a["b_d"], a["b_d"] * 1.15, a["b_d"] * 1.35, a["b_d"] * 1.6):
                for ph in (1.0, 0.85, 0.70):
                    cand = safe_residual([n_lp, n_hp, bb, ph])
                    if cand is None:
                        continue
                    grid.append((max(abs(v) for v in cand[0]),
                                 [n_lp, n_hp, bb, ph]))
    grid.sort(key=lambda t: t[0])
    starts.extend(g[1] for g in grid[:24])
    if debug:
        total_pts = 11 * 9 * 4 * 3
        if grid:
            print(f"[debug] 起点网格：{len(grid)}/{total_pts} 个物理可行，"
                  f"最小残差 {grid[0][0]:.3e} @ {grid[0][1]}")
            rdbg, sdbg, qcd, qbd = residual(grid[0][1])
            print(f"[debug]   该点残差分量 R1={rdbg[0]:+.3e} R2={rdbg[1]:+.3e} R3={rdbg[2]:+.3e}")
            print(f"[debug]   qm_core={qcd:.1f} qm_bp={qbd:.1f} 合计={qcd + qbd:.1f} "
                  f"p13={sdbg['p13']:.0f} p6={sdbg['p6']:.0f}")
        else:
            print(f"[debug] 起点网格：{total_pts} 个点全部物理不可行")

    # ---- 解的物理有效性检查 ----
    # Newton 只保证「残差为零」，不保证「这是发动机真实会走的那条分支」。
    # 深度节流时残差曲面有多个根，其中一部分对应高压转子超转、
    # 或风扇被反推到不合物理的转速——这些解数学上成立，工程上是假的。
    t2_d = design["站位"]["2"]["T*"]
    spd_ref = math.sqrt(t0t / t2_d)   # 换算转速 → 物理转速的折算

    def _plausible(xv):
        """物理有效性检查：返回 (是否接受, 警告列表)

        这里的尺度是「能不能算」，不是「合不合胃口」。
        只要转速、流量是正的有限值就接受，其余一切（转速偏高、涵道比外推到
        设计值的 3 倍以外、流量比贴着堵塞点）都只记一条警告，不拒绝求解。
        理由：把工程上"看着别扭"的点判成无解，会让人分不清是被物理卡住
        还是被代码卡住——上一次的 B≥0.5 硬闸门就是这么藏起来的。
        """
        n_lp, n_hp, bb, ph = xv
        if not all(isinstance(v, float) and math.isfinite(v) for v in xv):
            return False, []
        if n_lp <= 0.02 or n_hp <= 0.05 or bb < 0.0 or ph <= 0.0:
            return False, []

        warns = []
        if not (0.30 < n_lp < 1.30):
            warns.append(f"低压换算转速 {n_lp:.3f} 超出常规范围")
        if not (0.40 < n_hp < 1.30):
            warns.append(f"高压换算转速 {n_hp:.3f} 超出常规范围")
        if bb > 3.0 * a["b_d"]:
            warns.append(f"涵道比 {bb:.2f} 超出设计值的 3 倍")
        if ph > 1.02:
            warns.append(f"流量比 {ph:.3f} 超过堵塞点")
        if ph < 0.35:
            warns.append(f"流量比 {ph:.3f} 偏低，接近喘振边界")
        # 物理转速 = 换算转速 × √(T/T_d)，超转只是提示，不拒绝
        if n_hp * spd_ref > 1.08:
            warns.append(f"高压物理转速 {n_hp * spd_ref * 100:.0f}% 超转")
        if n_lp * spd_ref > 1.15:
            warns.append(f"低压物理转速 {n_lp * spd_ref * 100:.0f}% 超转")
        return True, warns

    sol, sol_warns = None, []
    for xc in starts:
        cand = _newton(xc)
        if cand is None:
            continue
        ok, warns = _plausible(cand[0])
        if ok:
            sol, sol_warns = cand, warns
            break
    if sol is None and grid:
        # Newton 全灭之后的兜底：在网格最优点附近做坐标模式搜索。
        # 低空工况的残差曲面又陡又有折点，Newton 拿不到可靠方向，
        # 但曲面本身是连续的——逐维试探能把残差压下去，也能据此判断
        # 「到底是数值不收敛，还是方程组真的没有零点」。
        def _polish(x_start):
            bx = list(x_start)
            br = max(abs(v) for v in residual(bx)[0])
            step = 0.08
            for _ in range(80):
                if br < 1e-6:
                    break
                moved = False
                for j in range(len(bx)):
                    for sgn in (1.0, -1.0):
                        xt = list(bx)
                        xt[j] += sgn * step
                        cand = safe_residual(xt)
                        if cand is None:
                            continue
                        n2 = max(abs(v) for v in cand[0])
                        if n2 < br:
                            bx, br, moved = xt, n2, True
                if not moved:
                    step *= 0.5
                    if step < 1e-5:
                        break
            return bx, br

        best = None
        for g in grid[:8]:
            bx, br = _polish(g[1])
            if best is None or br < best[1]:
                best = (bx, br)
        if debug and best is not None:
            print(f"[debug] 网格兜底精化：残差 {best[1]:.3e} @ {['%.3f' % v for v in best[0]]}")
        if best is not None and best[1] < 1e-6:
            ok, warns = _plausible(best[0])
            if ok:
                sol = (best[0], residual(best[0])[0])
                sol_warns = warns

    if sol is None:
        raise RuntimeError(
            f"非设计点无解或超出模型适用范围：H={H}, Ma={Ma0}, T45={t45:.0f} K"
            f"（试了 {len(starts)} 个起点；"
            f"失败分布：{_summ(_diag.get('tag', []))}；"
            f"最后非法原因：{_diag.get('why', '未知')}）"
        )
    x, r = sol

    if debug:
        r0, s0, qc0, qb0 = residual(x)
        print(f"[debug] 解 N_LP={x[0]:.4f} N_HP={x[1]:.4f} B={x[2]:.4f}")
        print(f"[debug]   残差 = {['%.3e' % v for v in r0]}")
        print(f"[debug]   qm_core={qc0:.4f} (设计 {a['qm_core_d']:.4f})  qm_bp={qb0:.4f}")
        print(f"[debug]   t2={s0['t2']:.3f} p2={s0['p2']:.1f} frac_4c={s0['frac_4c']:.5f}")
        print(f"[debug]   t4={s0['t4']:.2f} t45={s0['t45']:.1f} f={s0['f']:.5f} "
              f"frac_4a={s0['frac_4a']:.5f}")
        print(f"[debug]   t4a={s0['t4a']:.2f} t5={s0['t5']:.2f} p5={s0['p5']:.1f} "
              f"t6={s0['t6']:.2f} p6={s0['p6']:.1f}")

    r, s, qm_core, qm_bp = residual(x)
    if max(abs(v) for v in r) > 1e-6:
        raise RuntimeError(f"非设计点收敛残差过大: {r}")

    # ------------------------------------------------------------ 性能
    qm_4c = qm_core * s["frac_4c"]
    nz_c = nozzle.exit_flow(s["p6"], s["t6"], pa, g_gas, c["sigma_e_core"])
    nz_b = nozzle.exit_flow(s["p13"], s["t13"], pa, g_air, 1.0)
    mom_c = qm_4c * nz_c["V"] + (nz_c["p"] - pa) * a["a9"]
    mom_b = qm_bp * nz_b["V"] + (nz_b["p"] - pa) * a["a19"]
    mom_in = (qm_core + qm_bp) * v0
    # 内涵/外涵各自分担的推力（含各自的进口冲压阻力）
    f_core = mom_c - qm_core * v0
    f_bypass = mom_b - qm_bp * v0
    f_thrust = f_core + f_bypass
    # 燃油只喷给真正进燃烧室的那部分空气（core_frac），不是全部核心流量
    qm_fuel = s["f"] * qm_core * s["cf"]

    return {
        "飞行": {"H": H, "Ma0": Ma0, "T0": t0, "p0": p0, "V0": v0},
        "控制": {"T45": t45},
        "警告": sol_warns,
        "解": {
            "N̄_LP": s["n_lp"], "N̄_HP": s["n_hp"], "B": s["b"],
            "π_fan": s["pi_fan"], "π_bp": s["pi_bp"], "π_hpc": s["pi_hpc"],
            "π_HPT": s["p45"] / s["p5"], "π_LPT": s["p5"] / s["p6"],
        },
        "站位": {
            "2": {"T*": s["t2"], "p*": s["p2"]},
            "22": {"T*": s["t22"], "p*": s["pi_fan"] * s["p2"]},
            "13": {"T*": s["t13"], "p*": s["p13"]},
            "3": {"T*": s["t3"], "p*": s["p3"]},
            "4": {"T*": s["t4"], "p*": s["p4"]},
            "45": {"T*": s["t45"], "p*": s["p45"]},
            "4a": {"T*": s["t4a"]},
            "5": {"T*": s["t5"], "p*": s["p5"]},
            "4c": {"T*": s["t4c"]},
            "6": {"T*": s["t6"], "p*": s["p6"]},
        },
        "流量": {"qm_core": qm_core, "qm_bp": qm_bp, "qm_fuel": qm_fuel},
        "性能": {
            "F": f_thrust,
            "Fs": f_thrust / (qm_core + qm_bp),   # 按总流量算的比推力
            "sfc": 3600.0 * qm_fuel / f_thrust,
            "f": s["f"],
            "燃油流量": qm_fuel,
            "涵道比": qm_bp / qm_core,
            "推力比": f_bypass / max(f_core, 1e-9),
            # 涡轮落压比在非设计点是关键中间量，之前没往上报，
            # 想核对的时候只能自己拿 p5/p6 反算，容易算错站号
            "π_HPT": s["p45"] / s["p5"] if s["p5"] > 0 else float("nan"),
            "π_LPT": s["p5"] / s["p6"] if s["p6"] > 0 else float("nan"),
            "总增压比": s["pi_fan"] * s["pi_bp"] * s["pi_hpc"],
            "内涵喷管壅塞": nz_c["壅塞"],
            "外涵喷管壅塞": nz_b["壅塞"],
        },
        "残差": r,
    }


def _solve_n(m: list[list[float]], rhs: list[float]):
    """高斯消元（带部分主元）解 n×n 线性方程组，奇异返回 None

    原来写的是 3×3 克拉默法则。未知数扩到 4 个（多了风扇流量比 φ）之后，
    克拉默法则手写 4 个行列式很容易抄错，干脆换成通用消元，维度随 jac 走。
    """
    n = len(rhs)
    a = [list(m[i]) + [rhs[i]] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-14:
            return None
        a[col], a[piv] = a[piv], a[col]
        pval = a[col][col]
        for r in range(col + 1, n):
            f = a[r][col] / pval
            if f == 0.0:
                continue
            for k in range(col, n + 1):
                a[r][k] -= f * a[col][k]
    out = [0.0] * n
    for i in range(n - 1, -1, -1):
        acc = a[i][n] - sum(a[i][j] * out[j] for j in range(i + 1, n))
        out[i] = acc / a[i][i]
    return out