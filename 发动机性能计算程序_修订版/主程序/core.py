# -*- coding: utf-8 -*-
"""
发动机热力计算核心
定比热容法，分别排气双轴涡扇 / 单轴涡喷
设计点 + 双喷管面积匹配的非设计点 + 参数影响

v3 修改（按修改建议）：
  P0-1 similarity() 改为双喷管面积匹配：以涵道比为待求量，同时满足内涵与外涵设计面积
  P0-2 B=0 时跳过外涵喷管，外涵各量置空，涡喷工况可独立运行
  P0-3 站位输出同时给出总温总压与静温静压，面积明确定义为喷管出口截面积
  P1   新增 validate_params()，核心与界面共用一套输入校验
  P1   build_all() 保留全部采样点、状态与失败原因
"""
import math

CP, CPG = 1.005, 1.158
GAM, GAMG = 1.4, 1.33
R = 0.287
HU = 42900.0
EXP_A = (GAM - 1) / GAM
PI_CR_A = (1 + (GAM - 1) / 2) ** (GAM / (GAM - 1))
PI_CR_G = (1 + (GAMG - 1) / 2) ** (GAMG / (GAMG - 1))

FIELD_CN = {
    'n': '学号后两位', 'B': '涵道比', 'T4': '燃烧室出口总温', 'H': '飞行高度',
    'Ma': '飞行马赫数', 'pi_fan': '风扇增压比', 'pi_lpc': '增压级增压比',
    'pi_hpc': '高压压气机增压比', 'eta_fan': '风扇效率', 'eta_lpc': '增压级效率',
    'eta_hpc': '高压压气机效率', 'eta_hpt': '高压涡轮效率', 'eta_lpt': '低压涡轮效率',
    'eta_b': '燃烧效率', 'eta_hpm': '高压轴机械效率', 'eta_lpm': '低压轴机械效率',
    'eta_mp': '功率提取机械效率', 'sig_i': '进气道总压恢复', 'sig_b': '燃烧室总压恢复',
    'sig_byp': '外涵道总压恢复', 'sig_e': '内涵喷管总压恢复', 'sig_e2': '外涵喷管总压恢复',
    'd1': '高压涡轮冷却气比例', 'd2': '低压涡轮冷却气比例', 'beta': '附件引气比例',
    'ct0': '功率提取', 'qm': '空气流量',
}


def default_params():
    """学号后两位 66 的设计点"""
    return dict(
        n=66, B=6.64, T4=1798.0, H=11.32, Ma=0.80,
        pi_fan=1.85, pi_lpc=1.75, pi_hpc=11.12,
        eta_fan=0.900, eta_lpc=0.890, eta_hpc=0.870,
        eta_hpt=0.900, eta_lpt=0.910, eta_b=0.990,
        eta_hpm=0.990, eta_lpm=0.990, eta_mp=0.980,
        sig_i=0.990, sig_b=0.960, sig_byp=0.980, sig_e=0.990, sig_e2=0.990,
        d1=0.050, d2=0.050, beta=0.010, ct0=3.0,
        qm=126.0,
    )


def from_student_id(n):
    """按学号后两位生成三个给定参数"""
    return dict(n=int(n), B=round(4 + 0.04 * n, 2),
                T4=1600.0 + 3.0 * n, H=round(10 + 0.02 * n, 2))


def atmos(h_km):
    if h_km < 11.0:
        return 288.15 - 6.5 * h_km, 101330.0 * (1 - h_km / 44.308) ** 5.2553
    return 216.7, 22700.0 * math.exp((11.0 - h_km) / 6.338)


# ------------------------------------------------------------------ 输入校验
def validate_params(p):
    """校验输入，返回 [(字段, 提示)]"""
    errs = []
    for k, v in p.items():
        if v is None:
            errs.append((k, '不是有效数值'))
        elif isinstance(v, float) and not math.isfinite(v):
            errs.append((k, '不是有效数值'))
        elif isinstance(v, bool) or not isinstance(v, (int, float)):
            errs.append((k, '不是有效数值'))
    if errs:
        return errs

    def chk(k, lo, hi, lo_open=False, hi_open=False, msg=''):
        v = p[k]
        bad = (v <= lo if lo_open else v < lo) or (v >= hi if hi_open else v > hi)
        if bad:
            l = '(' if lo_open else '['
            r = ')' if hi_open else ']'
            hint = '，' + msg if msg else ''
            errs.append((k, '应在 %s%.6g, %.6g%s 内%s' % (l, lo, hi, r, hint)))

    if abs(p['n'] - round(p['n'])) > 1e-9 or not (0 <= p['n'] <= 99):
        errs.append(('n', '应为 0~99 的整数'))
    chk('B', 0.0, 30.0, msg='涵道比不能为负')
    chk('T4', 900.0, 2500.0)
    chk('H', 0.0, 25.0)
    chk('Ma', 0.0, 3.0)
    chk('qm', 1e-6, 5000.0, lo_open=True)
    # 风扇与增压级允许等于 1（B=0 的涡喷工况），高压压气机必须大于 1
    for k in ('pi_fan', 'pi_lpc'):
        chk(k, 1.0, 60.0, msg='可为 1（无该部件）')
    chk('pi_hpc', 1.0, 60.0, lo_open=True)
    for k in ('eta_fan', 'eta_lpc', 'eta_hpc', 'eta_hpt', 'eta_lpt',
              'eta_b', 'eta_hpm', 'eta_lpm', 'eta_mp'):
        chk(k, 0.0, 1.0, lo_open=True, msg='效率应在 (0, 1] 内')
    for k in ('sig_i', 'sig_b', 'sig_byp', 'sig_e', 'sig_e2'):
        chk(k, 0.0, 1.0, lo_open=True, msg='总压恢复系数应在 (0, 1] 内')
    for k in ('d1', 'd2', 'beta'):
        chk(k, 0.0, 1.0, msg='比例不能为负')
    chk('ct0', 0.0, 500.0)
    s = p['d1'] + p['d2'] + p['beta']
    if s >= 1.0:
        errs.append(('d1', '冷却气与引气比例之和应小于 1（当前 %.3f）' % s))
    return errs


# ------------------------------------------------------------------ 单点计算
def run_point(p, inlet=None, t4=None, b=None):
    """单点计算。inlet=(T1*,p1*,p0,V0,Ma) 用于非设计点相似换算"""
    ma = p['Ma'] if inlet is None else inlet[4]
    bb = p['B'] if b is None else b
    T4 = p['T4'] if t4 is None else t4

    errors = validate_params(dict(p, B=bb, T4=T4, Ma=ma))
    if errors:
        raise ValueError('；'.join(f'{FIELD_CN.get(k, k)} {msg}' for k, msg in errors))
    if inlet is None:
        T0, p0 = atmos(p['H'])
        V0 = math.sqrt(GAM * R * 1000 * T0) * ma
        tr = 1 + (GAM - 1) / 2 * ma ** 2
        T1 = T0 * tr
        p1 = p['sig_i'] * p0 * tr ** (GAM / (GAM - 1))
    else:
        T1, p1, p0, V0, ma = inlet
        T0 = None

    T22 = T1 * (1 + (p['pi_fan'] ** EXP_A - 1) / p['eta_fan'])
    p22 = p['pi_fan'] * p1
    w_fan = CP * (T22 - T1)

    T13, p13 = T22, p['sig_byp'] * p22

    T21 = T22 * (1 + (p['pi_lpc'] ** EXP_A - 1) / p['eta_lpc'])
    p21 = p['pi_lpc'] * p22
    w_lpc = CP * (T21 - T22)

    T3 = T21 * (1 + (p['pi_hpc'] ** EXP_A - 1) / p['eta_hpc'])
    p3 = p['pi_hpc'] * p21
    w_hpc = CP * (T3 - T21)

    p4 = p['sig_b'] * p3
    den = HU * p['eta_b'] - CPG * T4
    if den <= 0:
        raise ValueError('燃烧室出口总温过高，超出燃油加热能力')
    f = (CPG * T4 - CP * T3) / den
    if f <= 0:
        raise ValueError('油气比为负：燃烧室出口总温低于压气机出口温度')

    d1, d2, be = p['d1'], p['d2'], p['beta']
    w3a = 1 - be - d1 - d2
    if w3a <= 0:
        raise ValueError('引气与冷却气比例之和过大')
    w4 = w3a * (1 + f)
    w4a, w4c = w4 + d1, w4 + d1 + d2

    T4a = (w4 * CPG * T4 + d1 * CP * T3) / (CPG * w4a)
    dT_h = w_hpc / (w4a * CPG * p['eta_hpm'])
    T45 = T4a - dT_h
    r_h = 1 - dT_h / (T4a * p['eta_hpt'])
    if r_h <= 0.02:
        raise ValueError('高压涡轮功率不足（压气机耗功过大）')
    pi_hpt = r_h ** (-GAMG / (GAMG - 1))
    p45 = p4 / pi_hpt

    T4c = (w4a * CPG * T45 + d2 * CP * T3) / (CPG * w4c)
    lp = (1 + bb) * w_fan + w_lpc + p['ct0'] / p['eta_mp']
    dT_l = lp / (w4c * CPG * p['eta_lpm'])
    T5 = T4c - dT_l
    r_l = 1 - dT_l / (T4c * p['eta_lpt'])
    if r_l <= 0.02:
        raise ValueError('低压涡轮功率不足（风扇或涵道比过大）')
    pi_lpt = r_l ** (-GAMG / (GAMG - 1))
    p5 = p45 / pi_lpt

    def nozzle(Ts, ps, gam, beta_cr):
        npr = ps / p0
        if npr <= 1.02:
            raise ValueError('喷管落压比过小（%.2f），无法产生推力' % npr)
        if npr >= 1 / beta_cr:
            T = Ts * 2 / (gam + 1)
            p = ps * beta_cr
            M = 1.0
        else:
            M = math.sqrt(max(2 / (gam - 1) * (npr ** ((gam - 1) / gam) - 1), 0))
            T = Ts / (1 + (gam - 1) / 2 * M ** 2)
            p = p0
        V = M * math.sqrt(gam * R * 1000 * T)
        return M, T, p, V, p / (R * 1000 * T)

    # 内涵喷管：进口总压 sig_e*p5，总温 T5
    p9t = p['sig_e'] * p5
    M9, T9, p9, V9, rho9 = nozzle(T5, p9t, GAMG, 1 / PI_CR_G)
    A9 = w4c / (rho9 * V9)

    # 外涵喷管：B=0 时不存在
    if bb > 1e-9:
        p19t = p['sig_e2'] * p13
        M19, T19, p19, V19, rho19 = nozzle(T22, p19t, GAM, 1 / PI_CR_A)
        A19 = bb / (rho19 * V19)
        Fb = bb * V19 + (p19 - p0) * A19
        bypass_ok = True
    else:
        p19t = None
        M19 = T19 = p19 = V19 = rho19 = A19 = None
        Fb = 0.0
        bypass_ok = False

    Fc = w4c * V9 + (p9 - p0) * A9
    F = Fc + Fb - (1 + bb) * V0
    if F <= 1.0:
        raise ValueError('净推力为零或负，参数组合不合理')
    Fs = F / (1 + bb)
    sfc = 3600 * f * w3a / F
    m_all = p['qm']
    m_core = m_all / (1 + bb)
    F_total = Fs * m_all
    fuel = f * w3a * m_core

    return dict(
        H=p['H'] if inlet is None else None, Ma=ma, B=bb,
        T0=T0, p0=p0, T0t=T1, p0t=p1 / p["sig_i"], V0=V0, T1=T1, p1=p1,
        T22=T22, p22=p22, T13=T13 if bypass_ok else None, p13=p13 if bypass_ok else None, T21=T21, p21=p21,
        T3=T3, p3=p3, T4=T4, p4=p4, T4a=T4a, T45=T45, p45=p45, T4c=T4c,
        T5=T5, p5=p5,
        T9t=T5, p9t=p9t, T9=T9, p9=p9, M9=M9, V9=V9, A9=A9, rho9=rho9,
        T19t=(T22 if bypass_ok else None), p19t=p19t,
        T19=T19, p19=p19, M19=M19, V19=V19, A19=A19, rho19=rho19,
        f=f, w3a=w3a, w4=w4, w4a=w4a, w4c=w4c,
        pi_hpt=pi_hpt, pi_lpt=pi_lpt,
        pi_total=p['pi_fan'] * p['pi_lpc'] * p['pi_hpc'],
        F=F, Fs=Fs, sfc=sfc, m_core=m_core, m_all=m_core * (1 + bb),
        A9abs=A9 * m_core,
        A19abs=(A19 * m_core) if bypass_ok else 0.0,
        F_total=F_total, fuel=fuel, qm=m_all,
        Fc=Fc, Fb=Fb, core_net=(Fc - V0) * m_core, bypass_net=(Fb - bb * V0) * m_core,
        npr9=p9t / p0, npr19=(p19t / p0) if bypass_ok else None,
        core_share=(Fc - V0) / F,
        w_fan=w_fan, w_lpc=w_lpc, w_hpc=w_hpc,
        bypass_ok=bypass_ok,
    )


# ------------------------------------------------------------------ 非设计点
def _solve_bypass_area(p, inlet, ref, n=80):
    """求使外涵出口面积等于设计值的涵道比（双喷管面积匹配）

    残差随涵道比不是单调的，先网格扫描找所有变号区间，再逐段二分，
    最后取离设计涵道比最近的那个根（保证沿同一条物理分支连续）。
    """
    def resid(B):
        r = run_point(p, inlet=inlet, t4=p['T4'], b=B)
        m_core = ref['A9abs'] / r['A9']
        return m_core * r['A19'] - ref['A19abs'], r, m_core

    Bd = ref['B']
    lo = 0.15
    hi = min(25.0, max(3.0 * Bd, 12.0))
    pts = []
    for i in range(n + 1):
        B = lo + (hi - lo) * i / n
        try:
            f, r, m = resid(B)
            pts.append((B, f))
        except ValueError:
            continue
    if len(pts) < 2:
        raise ValueError('涵道比 0.15~3 倍设计值内都无法计算，无可行解')

    roots = []
    for (b1, f1), (b2, f2) in zip(pts, pts[1:]):
        if f1 == 0.0:
            roots.append(b1)
        elif f1 * f2 < 0:
            a, c, fa = b1, b2, f1
            for _ in range(60):
                mid = 0.5 * (a + c)
                fm, _, _ = resid(mid)
                if fa * fm <= 0:
                    c = mid
                else:
                    a, fa = mid, fm
            roots.append(0.5 * (a + c))
    if not roots:
        raise ValueError('外涵面积残差在涵道比 %.2f~%.2f 内无变号，无可行解' % (lo, hi))

    best = min(roots, key=lambda b: abs(b - Bd))
    fB, rB, m_core = resid(best)
    return best, rB, m_core, fB


class OffDesign:
    """定几何非设计点：三未知量（低压换算转速、高压换算转速、涵道比）

    三条匹配方程：
      R1 内涵流量与高压换算转速、压比一致
      R2 涵道比乘内涵流量 = 外涵流量（外涵流量由外涵喷管面积反算）
      R3 总流量与低压换算转速、进口气流参数一致
    两个喷管的出口面积都在方程里出现，因此解同时满足两只喷管。
    """

    def __init__(self, p):
        self.p = dict(p)
        d = run_point(self.p)
        self.d = d
        self.A9 = d['A9abs']
        self.A19 = d['A19abs']
        self.mc_d = d['m_core']
        self.mt_d = d['m_all']
        self.p2d, self.T2d = d['p1'], d['T1']
        self.p3d, self.T3d = d['p3'], d['T3']
        self.pi_f0 = self.p['pi_fan']
        self.pi_b0 = self.p['pi_lpc']
        self.pi_h0 = self.p['pi_hpc']
        self.ef0 = self.p['eta_fan']
        self.eb0 = self.p['eta_lpc']
        self.eh0 = self.p['eta_hpc']

    @staticmethod
    def _psi(n, k):
        return 1.0 - k * (1.0 - n) ** 2

    @staticmethod
    def _eta(n, e0):
        a = 0.20 if n < 1.0 else 0.35
        return e0 * (1.0 - a * (1.0 - n) ** 2)

    def cycle(self, nlp, nhp, b, h, ma, t4):
        q = dict(self.p)
        q['pi_fan'] = 1 + (self.pi_f0 - 1) * self._psi(nlp, 0.62) * nlp ** 2
        q['pi_lpc'] = 1 + (self.pi_b0 - 1) * self._psi(nlp, 0.62) * nlp ** 2
        q['pi_hpc'] = 1 + (self.pi_h0 - 1) * self._psi(nhp, 0.80) * nhp ** 2
        q['eta_fan'] = self._eta(nlp, self.ef0)
        q['eta_lpc'] = self._eta(nlp, self.eb0)
        q['eta_hpc'] = self._eta(nhp, self.eh0)
        q['B'] = b
        q['H'] = h
        q['Ma'] = ma
        r = run_point(q, t4=t4)
        rho19 = r['p19'] / (R * 1000 * r['T19'])
        r['a19'] = 1.0 / (rho19 * r['V19'])
        return r

    def resid(self, x, h, ma, t4):
        nlp, nhp, b = x
        if not (0.05 < nlp < 1.6 and 0.05 < nhp < 1.6 and 0.05 < b <= 30):
            return [1e3, 1e3, 1e3]
        try:
            r = self.cycle(nlp, nhp, b, h, ma, t4)
        except ValueError:
            return [1e3, 1e3, 1e3]
        mc = self.A9 / r['A9']
        mb = self.A19 / r['a19']
        R1 = mc / self.mc_d - nhp ** 0.8 * (r['p3'] / self.p3d) / math.sqrt(r['T3'] / self.T3d)
        R2 = (b * mc - mb) / self.mt_d
        R3 = (mc + mb) / self.mt_d - nlp ** 0.8 * (r['p1'] / self.p2d) / math.sqrt(r['T1'] / self.T2d)
        return [R1, R2, R3]

    def solve(self, h, ma, t4, x0=None, tol=1e-9, itmax=60):
        x = list(x0 or [1.0, 1.0, self.p['B']])
        f = self.resid(x, h, ma, t4)
        for _ in range(itmax):
            if max(abs(v) for v in f) < tol:
                break
            J = [[0.0] * 3 for _ in range(3)]
            for j in range(3):
                dx = 1e-5 * max(abs(x[j]), 1e-3)
                xx = list(x)
                xx[j] += dx
                fj = self.resid(xx, h, ma, t4)
                for i in range(3):
                    J[i][j] = (fj[i] - f[i]) / dx
            det = (J[0][0] * (J[1][1] * J[2][2] - J[1][2] * J[2][1])
                   - J[0][1] * (J[1][0] * J[2][2] - J[1][2] * J[2][0])
                   + J[0][2] * (J[1][0] * J[2][1] - J[1][1] * J[2][0]))
            if abs(det) < 1e-14:
                break
            b = [-v for v in f]
            inv = 1.0 / det
            dxs = [
                inv * (b[0] * (J[1][1] * J[2][2] - J[1][2] * J[2][1])
                       - J[0][1] * (b[1] * J[2][2] - J[1][2] * b[2])
                       + J[0][2] * (b[1] * J[2][1] - J[1][1] * b[2])),
                inv * (J[0][0] * (b[1] * J[2][2] - J[1][2] * b[2])
                       - b[0] * (J[1][0] * J[2][2] - J[1][2] * J[2][0])
                       + J[0][2] * (J[1][0] * b[2] - b[1] * J[2][0])),
                inv * (J[0][0] * (J[1][1] * b[2] - b[1] * J[2][1])
                       - J[0][1] * (J[1][0] * b[2] - b[1] * J[2][0])
                       + b[0] * (J[1][0] * J[2][1] - J[1][1] * J[2][0])),
            ]
            step = 1.0
            while step > 1e-4:
                xn = [x[i] + step * dxs[i] for i in range(3)]
                fn = self.resid(xn, h, ma, t4)
                if max(abs(v) for v in fn) < max(abs(v) for v in f):
                    x, f = xn, fn
                    break
                step *= 0.5
            else:
                break
        if max(abs(v) for v in f) > 1e-6:
            raise ValueError('非设计点迭代未收敛（残差 %.2e）' % max(abs(v) for v in f))
        nlp, nhp, b = x
        r = self.cycle(nlp, nhp, b, h, ma, t4)
        mc = self.A9 / r['A9']
        mb = self.A19 / r['a19']
        F = mc * r['F']
        return dict(H=h, Ma=ma, B=b, THRUST=F, Fs=r['Fs'], sfc=r['sfc'],
                    m_all=mc + mb, m_core=mc, T4=t4, V9=r['V9'],
                    theta=r['T1'] / self.d['T1'], residuals=tuple(f),
                    area_resid=b * mc * r['a19'] - self.A19,
                    A19=b * mc * r['a19'], mode='matched', note='',
                    NLP=nlp, NHP=nhp, npr9=r['npr9'], npr19=r['npr19'],
                    T3=r['T3'], T45=r['T45'], p3=r['p3'])


def similarity(p, h_km, ma, ref):
    """非设计点计算

    mode='area_only'：双喷管面积匹配，涵道比为待求量，面积残差≈0
    mode='approx' ：该工况找不到满足外涵面积的涵道比，退回固定涵道比近似，
                    同时给出面积残差，供图表与导出标注
    """
    T0, p0 = atmos(h_km)
    V0 = math.sqrt(GAM * R * 1000 * T0) * ma
    tr = 1 + (GAM - 1) / 2 * ma ** 2
    T1 = T0 * tr
    p1 = p['sig_i'] * p0 * tr ** (GAM / (GAM - 1))
    theta = T1 / ref['T1']
    inlet = (T1, p1, p0, V0, ma)

    if ref['A19abs'] <= 0:                      # 无外涵：只按内涵面积定流量
        r = run_point(p, inlet=inlet, t4=p['T4'], b=0.0)
        m_core = ref['A9abs'] / r['A9']
        return dict(H=h_km, Ma=ma, B=0.0, THRUST=m_core * r['F'], Fs=r['Fs'],
                    sfc=r['sfc'], m_all=m_core, m_core=m_core, T4=r['T4'],
                    V9=r['V9'], theta=theta, area_resid=0.0, A19=0.0,
                    mode='single', note='无外涵')

    try:
        B, r, m_core, resid = _solve_bypass_area(p, inlet, ref)
        return dict(H=h_km, Ma=ma, B=B, THRUST=m_core * r['F'], Fs=r['Fs'],
                    sfc=r['sfc'], m_all=m_core * (1 + B), m_core=m_core,
                    T4=r['T4'], V9=r['V9'], theta=theta, area_resid=resid,
                    A19=m_core * r['A19'], mode='area_only', note='固定部件参数，仅匹配面积')
    except ValueError as e:
        # 退回固定涵道比近似
        r = run_point(p, inlet=inlet, t4=p['T4'])
        m_core = ref['A9abs'] / r['A9']
        resid = m_core * r['A19'] - ref['A19abs']
        return dict(H=h_km, Ma=ma, B=r['B'], THRUST=m_core * r['F'], Fs=r['Fs'],
                    sfc=r['sfc'], m_all=m_core * (1 + r['B']), m_core=m_core,
                    T4=r['T4'], V9=r['V9'], theta=theta, area_resid=resid,
                    A19=m_core * r['A19'], mode='approx', note=str(e))


# ------------------------------------------------------------------ 全部结果
def _rec(x, fn):
    try:
        return dict(x=x, ok=True, r=fn(), reason='')
    except ValueError as e:
        return dict(x=x, ok=False, r=None, reason=str(e))


def build_all(p):
    """计算全部结果。所有扫描点保留坐标与状态，失败点带原因。"""
    d = run_point(p)
    try:
        tj = run_point(p, b=0.0)
        tj_err = ''
    except ValueError as e:
        tj = None
        tj_err = str(e)

    # 经验匹配模型。退回面积匹配时单独标记。
    od = None
    if d['A19abs'] > 0:
        try:
            od = OffDesign(p)
        except ValueError:
            od = None

    def non_design(h, ma, prev):
        if od is not None:
            try:
                r = od.solve(h, ma, p['T4'], x0=prev)
                return r, [r['NLP'], r['NHP'], r['B']]
            except ValueError as e:
                try:
                    r = similarity(p, h, ma, d)
                    r['note'] = f"{e}。{r['note']}"
                    return r, None
                except ValueError as e2:
                    raise ValueError('三未知量：%s；相似换算：%s' % (e, e2))
        r = similarity(p, h, ma, d)
        return r, None

    speed = []
    prev = [1.0, 1.0, p['B']]
    for ma in sorted({i / 100 for i in range(40, 101, 5)} | {p['Ma']}):
        rec = _rec(ma, lambda ma=ma: non_design(p['H'], ma, prev)[0])
        if rec['ok']:
            prev = [rec['r'].get('NLP', 1.0), rec['r'].get('NHP', 1.0), rec['r']['B']]
        speed.append(rec)
    hs = sorted(set(range(8, 21)) | {p['H']})
    alt = []
    prev = [1.0, 1.0, p['B']]
    for h in hs:
        rec = _rec(h, lambda h=h: non_design(h, p['Ma'], prev)[0])
        if rec['ok']:
            prev = [rec['r'].get('NLP', 1.0), rec['r'].get('NHP', 1.0), rec['r']['B']]
        alt.append(rec)

    def safe(**kw):
        q = dict(p)
        q.update(kw)
        return run_point(q)

    nB = max(8, min(10, int(d['B']) + 4))
    b_values = sorted({round(d['B'] * k / nB, 3) for k in range(nB)} | {d['B']})
    sweep_B = [_rec(b, lambda b=b: safe(B=b)) for b in b_values]
    t4s = sorted(set([d['T4'] - 300 + 50 * k for k in range(0, 7)] + [d['T4'], d['T4'] + 150]))
    sweep_T4 = [_rec(float(t), lambda t=t: safe(T4=float(t)))
                for t in t4s if 900 <= t <= 2500]
    sweep_opr = []
    for opr in [d['pi_total'] * f for f in (0.45, 0.60, 0.75, 0.85, 1.0, 1.10, 1.20)]:
        def fn(opr=opr):
            q = dict(p)
            q['pi_hpc'] = opr / (p['pi_fan'] * p['pi_lpc'])
            return run_point(q)
        sweep_opr.append(_rec(opr, fn))
    sweep_pf = []
    tot = p['pi_fan'] * p['pi_lpc'] * p['pi_hpc']
    for pf in [p['pi_fan'] * f for f in (0.78, 0.86, 0.93, 1.0, 1.08, 1.16, 1.24)]:
        def fn(pf=pf):
            q = dict(p)
            q['pi_fan'] = pf
            q['pi_hpc'] = tot / (pf * p['pi_lpc'])
            return run_point(q)
        sweep_pf.append(_rec(pf, fn))
    sweep_beta = [_rec(bt * 100, lambda bt=bt: safe(beta=bt))
                  for bt in (0.0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06)]

    eff = []
    for key, label in (('eta_fan', '风扇效率'), ('eta_lpc', '增压级效率'),
                       ('eta_hpc', '高压压气机效率'), ('eta_hpt', '高压涡轮效率'),
                       ('eta_lpt', '低压涡轮效率'), ('eta_b', '燃烧效率'),
                       ('eta_hpm', '高压轴机械效率'), ('eta_lpm', '低压轴机械效率')):
        base = p[key]
        if base + 0.01 > 1.0:
            eff.append(dict(name=label, dsfc=None, dFs=None, ok=False,
                            reason='效率已接近上限 1.0，无法再加 1 个百分点'))
            continue
        try:
            r = safe(**{key: base + 0.01})
            eff.append(dict(name=label, dsfc=(r['sfc'] / d['sfc'] - 1) * 100,
                            dFs=(r['Fs'] / d['Fs'] - 1) * 100, ok=True, reason=''))
        except ValueError as e:
            eff.append(dict(name=label, dsfc=None, dFs=None, ok=False, reason=str(e)))

    return dict(params=dict(p), design=d, turbojet=tj, turbojet_err=tj_err,
                speed=speed, alt=alt,
                sweep_B=sweep_B, sweep_T4=sweep_T4, sweep_opr=sweep_opr,
                sweep_pf=sweep_pf, sweep_beta=sweep_beta, eff=eff)


if __name__ == '__main__':
    r = build_all(default_params())
    d = r['design']
    print('设计点: F=%.2f kN  Fs=%.2f  sfc=%.5f' % (d['F_total'] / 1000, d['Fs'], d['sfc']))
    print('        m=%.2f kg/s  A9=%.4f  A19=%.4f m2' % (d['m_all'], d['A9abs'], d['A19abs']))
    if r['turbojet']:
        t = r['turbojet']
        print('涡喷(B=0): Fs=%.2f  sfc=%.5f  外涵面积=%s' % (t['Fs'], t['sfc'], t['A19abs']))
    ok = [x for x in r['speed'] if x['ok']]
    print('速度特性: %d/%d 点有效' % (len(ok), len(r['speed'])))
    for x in r['speed']:
        print('   Ma=%.2f %s' % (x['x'], ('THRUST=%.2f kN B=%.3f 面积残差=%.2e' %
              (x['r']['THRUST'] / 1000, x['r']['B'], x['r']['area_resid'])) if x['ok'] else ('失败: ' + x['reason'])))
    ok = [x for x in r['alt'] if x['ok']]
    print('高度特性: %d/%d 点有效' % (len(ok), len(r['alt'])))
