# -*- coding: utf-8 -*-
"""
变比热容热力计算核心（v2）
- 空气与燃气的 cp(T) 用标准物性表 + 线性插值
- 焓 h(T)=∫cp dT、熵函数 s0(T)=∫cp/T dT 由数值积分预先制表
- 压缩/膨胀用等熵关系 + 绝热效率（迭代求解）
- 分开排气双轴涡扇；B=0 时退化为单轴涡喷
"""
import math

R = 0.287          # kJ/(kg·K)
HU = 42900.0       # 航空煤油低热值 kJ/kg

# ---------------- 物性表（kJ/kg·K），温度 K
T_TAB = [200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 800,
         850, 900, 950, 1000, 1100, 1200, 1300, 1400, 1500, 1600, 1700,
         1800, 1900, 2000, 2200, 2400, 2600]
CPA_TAB = [1.003, 1.003, 1.005, 1.008, 1.014, 1.021, 1.030, 1.040, 1.051,
           1.063, 1.075, 1.087, 1.099, 1.110, 1.121, 1.131, 1.141, 1.159,
           1.179, 1.194, 1.207, 1.219, 1.231, 1.242, 1.251, 1.260, 1.267,
           1.281, 1.293, 1.302]
# 燃油燃烧产物（油气比约 0.02，即纯燃气）
CPG_TAB = [1.038, 1.048, 1.063, 1.078, 1.093, 1.105, 1.118, 1.132, 1.147,
           1.163, 1.178, 1.194, 1.210, 1.225, 1.239, 1.252, 1.265, 1.288,
           1.311, 1.331, 1.348, 1.363, 1.377, 1.390, 1.401, 1.410, 1.419,
           1.435, 1.448, 1.459]


def _interp(tab_x, tab_y, x):
    if x <= tab_x[0]:
        return tab_y[0]
    if x >= tab_x[-1]:
        return tab_y[-1]
    for i in range(len(tab_x) - 1):
        if tab_x[i] <= x <= tab_x[i + 1]:
            k = (x - tab_x[i]) / (tab_x[i + 1] - tab_x[i])
            return tab_y[i] + (tab_y[i + 1] - tab_y[i]) * k
    return tab_y[-1]


def cp_air(T):
    return _interp(T_TAB, CPA_TAB, T)


def cp_gas(T):
    return _interp(T_TAB, CPG_TAB, T)


def _build_h_s(tab_x, tab_cp):
    """返回 h(T)、s0(T) 的插值函数（从 200 K 起积分）"""
    n = 400
    lo, hi = tab_x[0], tab_x[-1]
    dT = (hi - lo) / (n - 1)
    Ts = [lo + i * dT for i in range(n)]
    hs = [0.0] * n
    ss = [0.0] * n
    for i in range(1, n):
        T0, T1 = Ts[i - 1], Ts[i]
        c0, c1 = _interp(tab_x, tab_cp, T0), _interp(tab_x, tab_cp, T1)
        hs[i] = hs[i - 1] + 0.5 * (c0 + c1) * dT
        ss[i] = ss[i - 1] + 0.5 * (c0 / T0 + c1 / T1) * dT
    return (lambda T: _interp(Ts, hs, T)), (lambda T: _interp(Ts, ss, T))


H_AIR, S_AIR = _build_h_s(T_TAB, CPA_TAB)
H_GAS, S_GAS = _build_h_s(T_TAB, CPG_TAB)


def gam(cp, T):
    return cp / (cp - R)


# ---------------- 部件过程


def comp_out(T_in, pi, eta):
    """压气机/风扇：由增压比与等熵效率求出口总温"""
    if pi <= 1.0:
        return T_in
    s_out = S_AIR(T_in) + R * math.log(pi)
    T_outs = _invert(S_AIR, s_out, T_in, 2600.0)
    h_out = H_AIR(T_in) + (H_AIR(T_outs) - H_AIR(T_in)) / eta
    return _invert(H_AIR, h_out, T_in, 2600.0)


def _invert(prop, target, lo=200.0, hi=2600.0):
    if not 200 <= lo <= hi <= 2600 or not prop(lo) <= target <= prop(hi):
        raise ValueError('目标焓或熵超出物性表求解范围')
    for _ in range(50):
        mid = (lo + hi) / 2
        if prop(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def turb_out(T_in, dT_demand, eta, use_gas=True):
    """涡轮：按需提取的焓降求出口总温，并返回落压比（不做功时 π=1 允许）"""
    if dT_demand < -1e-9:
        raise ValueError('涡轮需要输入功，工况不可行')
    h_f, s_f = (H_GAS, S_GAS) if use_gas else (H_AIR, S_AIR)
    h_in = h_f(T_in)
    h_out = h_in - dT_demand          # dT_demand 已是焓差
    T_out = _invert(h_f, h_out, hi=T_in)
    T_outs = _invert(h_f, h_in - dT_demand / eta, hi=T_in)
    pi = math.exp((s_f(T_in) - s_f(T_outs)) / R)
    if not (200.0 < T_out < 2600.0):
        raise ValueError('涡轮出口温度 %.0f K 超出物性表范围' % T_out)
    if pi < 1.0 - 1e-9:
        raise ValueError('涡轮落压比 %.3f 小于 1，工况不可行' % pi)
    return T_out, pi


def nozzle(Tt, pt, p0, use_gas=True):
    """收敛喷管：返回出口静温、静压、速度、密度

    落压比不足 1.02 时该工况在本模型适用范围之外，抛 ValueError 由调用方标记不可行，
    不再用人工速度下限凑出结果。
    """
    cp = cp_gas(Tt) if use_gas else cp_air(Tt)
    g = gam(cp, Tt)
    cr = ((g + 1) / 2) ** (g / (g - 1))
    npr = pt / p0
    if npr <= 1.02:
        raise ValueError('喷管落压比 %.3f 过低，超出模型适用范围' % npr)
    if npr >= cr:
        Te = Tt * 2 / (g + 1)
        pe = pt / cr
        Me = 1.0
    else:
        Me = math.sqrt(max(2 / (g - 1) * (npr ** ((g - 1) / g) - 1), 0))
        Te = Tt / (1 + (g - 1) / 2 * Me ** 2)
        pe = p0
    h_f = H_GAS if use_gas else H_AIR
    if not 200 <= Te <= Tt <= 2600:
        raise ValueError('喷管温度超出物性表范围')
    dh = h_f(Tt) - h_f(Te)
    if dh <= 0:
        raise ValueError('喷管可用焓降为负，工况不可行')
    V = math.sqrt(2 * 1000 * dh)
    rho = pe / (R * 1000 * Te)
    return Te, pe, V, rho


# 与主程序共享大气模型、参数及输入约束。
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '主程序'))
from core import atmos, default_params, validate_params


def run_point(p):
    """分开排气双轴涡扇设计点（变比热容）"""
    errors = validate_params(p)
    if errors:
        raise ValueError(str(errors))
    H, Ma, B, T4 = p['H'], p['Ma'], p['B'], p['T4']
    T0, p0 = atmos(H)
    V0 = math.sqrt(gam(cp_air(T0), T0) * R * 1000 * T0) * Ma
    tr = 1 + 0.2 * Ma ** 2
    T1 = T0 * tr
    p1 = p['sig_i'] * p0 * (T1 / T0) ** 3.5

    # 风扇 / 增压级 / 高压压气机
    T22 = comp_out(T1, p['pi_fan'], p['eta_fan'])
    p22 = p['pi_fan'] * p1
    w_fan = H_AIR(T22) - H_AIR(T1)
    T13, p13 = T22, p['sig_byp'] * p22
    T21 = comp_out(T22, p['pi_lpc'], p['eta_lpc'])
    p21 = p['pi_lpc'] * p22
    w_lpc = H_AIR(T21) - H_AIR(T22)
    T3 = comp_out(T21, p['pi_hpc'], p['eta_hpc'])
    p3 = p['pi_hpc'] * p21
    w_hpc = H_AIR(T3) - H_AIR(T21)

    # 燃烧室
    p4 = p['sig_b'] * p3
    available = HU * p['eta_b'] - H_GAS(T4)
    if available <= 0 or H_GAS(T4) <= H_AIR(T3):
        raise ValueError('燃烧室焓差或有效加热量非正')
    f = (H_GAS(T4) - H_AIR(T3)) / available

    d1, d2, be = p['d1'], p['d2'], p['beta']
    w3a = 1 - be - d1 - d2
    w4 = w3a * (1 + f)
    w4a, w4c = w4 + d1, w4 + d1 + d2

    # 高压涡轮：先按 4a 掺混，再按功平衡求温降
    T4a = _invert(H_GAS, (w4 * H_GAS(T4) + d1 * H_AIR(T3)) / w4a)
    dT_h = (w_hpc / p['eta_hpm']) / w4a          # 每 kg 燃气需提取的焓
    T45, pi_hpt = turb_out(T4a, dT_h, p['eta_hpt'])
    p45 = p4 / pi_hpt

    T4c = _invert(H_GAS, (w4a * H_GAS(T45) + d2 * H_AIR(T3)) / w4c)
    dT_l = ((1 + B) * w_fan + w_lpc + p['ct0'] / p['eta_mp']) / (w4c * p['eta_lpm'])
    T5, pi_lpt = turb_out(T4c, dT_l, p['eta_lpt'])
    p5 = p45 / pi_lpt

    Te9, p9, V9, rho9 = nozzle(T5, p['sig_e'] * p5, p0, True)
    A9 = w4c / (rho9 * V9)
    if B > 1e-9:                      # 有外涵才解外涵喷管
        Te19, p19, V19, rho19 = nozzle(T22, p['sig_e2'] * p13, p0, False)
        A19 = B / (rho19 * V19)
    else:
        Te19 = p19 = V19 = rho19 = None
        A19 = 0.0

    Fb = (B * V19 + (p19 - p0) * A19) if B > 1e-9 else 0.0
    F = (w4c * V9 + (p9 - p0) * A9) + Fb - (1 + B) * V0
    if F <= 0:
        raise ValueError('净推力非正')
    Fs = F / (1 + B)
    sfc = 3600 * f * w3a / F
    m_all = p['qm']
    m_core = m_all / (1 + B)
    return dict(F=F, Fs=Fs, sfc=sfc, F_total=Fs * m_all, fuel=f * w3a * m_core,
                m_core=m_core, m_all=m_all, B=B, T4=T4,
                T1=T1, p1=p1, T22=T22, p22=p22, T13=T13 if B > 1e-9 else None, p13=p13 if B > 1e-9 else None,
                T21=T21, p21=p21, T3=T3, p3=p3, p4=p4, f=f,
                T4a=T4a, T45=T45, p45=p45, T4c=T4c, T5=T5, p5=p5,
                T9=Te9, p9=p9, V9=V9, T19=Te19, p19=p19, V19=V19,
                A9abs=A9 * m_core, A19abs=A19 * m_core, w4c=w4c, w4a=w4a, w4=w4, w3a=w3a, Fb=Fb,
                w_fan=w_fan, w_lpc=w_lpc, w_hpc=w_hpc,
                V0=V0, p0=p0, T0=T0, H=H, Ma=Ma,
                npr9=p['sig_e'] * p5 / p0, npr19=p['sig_e2'] * p13 / p0 if B > 1e-9 else None,
                pi_total=p['pi_fan'] * p['pi_lpc'] * p['pi_hpc'])


if __name__ == '__main__':
    d = run_point(default_params())
    print('设计点: F=%.2f kN  Fs=%.1f  sfc=%.5f' % (d['F_total'] / 1000, d['Fs'], d['sfc']))
    for k in ('T22', 'T3', 'T4a', 'T45', 'T5', 'T9', 'V9', 'V19'):
        print('  %-5s %.2f' % (k, d[k]))
