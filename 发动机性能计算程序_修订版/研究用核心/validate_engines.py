# -*- coding: utf-8 -*-
"""现役机型验证：可行域分析 + 反解涡轮前温度

运行：python validate_engines.py

参考数据沿用原包，缺少逐项来源。温度拟合仅用于比较模型。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core2

ENG = [
    ('CFM56-5B4', 'A320ceo', 5.70, 32.6, 1.65, 0.0367, 324),
    ('CFM56-7B26', 'B737-800', 5.10, 28.5, 1.60, 0.0378, 334),
    ('V2500-A5', 'A320ceo', 5.40, 35.9, 1.60, 0.0387, 350),
    ('Trent 800', 'B777-200ER', 6.20, 40.7, 1.70, 0.0362, 377),
    ('GE90-115B', 'B777-300ER', 8.70, 42.0, 1.60, 0.0344, 366),
    ('GEnx-1B64', 'B787-8', 9.00, 41.0, 1.50, 0.0339, 370),
    ('Trent 1000', 'B787-9', 10.80, 42.0, 1.50, 0.0331, 367),
    ('LEAP-1A26', 'A320neo', 11.00, 40.0, 1.55, 0.0312, 409),
]
T4_GUESS = {'CFM56-5B4': 1750, 'CFM56-7B26': 1700, 'V2500-A5': 1780, 'Trent 800': 1800,
            'GE90-115B': 1800, 'GEnx-1B64': 1850, 'Trent 1000': 1850, 'LEAP-1A26': 1900}
T_LO, T_HI, N = 1150.0, 2100.0, 190


def calc(B, opr, fpr, t4):
    q = core2.default_params()
    q.update(H=0.0, Ma=0.0, B=B, T4=float(t4), pi_fan=fpr, pi_lpc=1.70,
             pi_hpc=opr / (fpr * 1.70), eta_fan=0.895, eta_lpc=0.885,
             eta_hpc=0.865, eta_hpt=0.895, eta_lpt=0.905, sig_i=0.99)
    return core2.run_point(q)


def scan(B, opr, fpr):
    """返回可行点列表 [(T4, sfc, Fs)]"""
    pts = []
    for i in range(N + 1):
        t = T_LO + (T_HI - T_LO) * i / N
        try:
            r = calc(B, opr, fpr, t)
            pts.append((t, r['sfc'], r['Fs']))
        except ValueError:
            continue
    return pts


def solve(pts, target, B, opr, fpr):
    """在可行点中找 sfc = target 的温度"""
    for (t1, s1, _), (t2, s2, _) in zip(pts, pts[1:]):
        if t2 - t1 > (T_HI - T_LO) / N + 1e-8:
            continue
        if (s1 - target) * (s2 - target) <= 0:
            a, b, fa = t1, t2, s1 - target
            for _ in range(50):
                mid = 0.5 * (a + b)
                try:
                    fm = calc(B, opr, fpr, mid)['sfc'] - target
                except ValueError:
                    break
                if fa * fm <= 0:
                    b = mid
                else:
                    a, fa = mid, fm
            else:
                return 0.5 * (a + b)
    return None


print('=' * 100)
print('机型参数拟合示例（变比热容核心，地面静止，原包参考值待核实）')
print('=' * 100)
print('%-11s %6s %7s %8s %10s %9s %11s %s'
      % ('机型', 'B', 'OPR', '参考sfc', '假设T4下', '偏差', '采样最小sfc', '所需T4/K'))
rows = []
for name, app, B, OPR, FPR, pub, fs_ref in ENG:
    t4 = T4_GUESS[name]
    try:
        r = calc(B, OPR, FPR, t4)
        sfc_nom, dev = r['sfc'], (r['sfc'] / pub - 1) * 100
    except ValueError as e:
        sfc_nom, dev = None, None
    pts = scan(B, OPR, FPR)
    if not pts:
        print('%-11s %6.2f %7.1f %8.4f %10s %9s %11s %s'
              % (name, B, OPR, pub, '—', '—', '—', '无可计算点（参数不匹配）'))
        rows.append((name, B, OPR, FPR, pub, t4, None, None, None, None, fs_ref))
        continue
    smin = min(p[1] for p in pts)
    t_at = [p[0] for p in pts if p[1] == smin][0]
    need = solve(pts, pub, B, OPR, FPR)
    flag = ('%.0f' % need) if need else ('低于采样最小值' if pub < smin else '未找到根')
    print('%-11s %6.2f %7.1f %8.4f %10s %9s %11.4f %s'
          % (name, B, OPR, pub,
             ('%.4f' % sfc_nom) if sfc_nom else '—',
             ('%+.1f%%' % dev) if dev is not None else '—', smin, f'{flag}（采样最低点 {t_at:.0f} K）'))
    rows.append((name, B, OPR, FPR, pub, t4, sfc_nom, dev, need, smin, fs_ref))

print()
print('=' * 100)
print('反解温度后的单位推力与估算值对比（误差保留）')
print('=' * 100)
print('%-11s %10s %14s %10s' % ('机型', '估算 Fs', '反解后 Fs', '偏差'))
for name, B, OPR, FPR, pub, t4, sfc_nom, dev, need, smin, fs_ref in rows:
    if need is None:
        print('%-11s %10d %14s %10s' % (name, fs_ref, '未拟合', '—'))
        continue
    fs = calc(B, OPR, FPR, need)['Fs']
    print('%-11s %10d %14.1f %9.1f%%' % (name, fs_ref, fs, (fs / fs_ref - 1) * 100))

print()
print(f'扫描范围 {T_LO:g} 至 {T_HI:g} K，间隔 {(T_HI-T_LO)/N:g} K。最小值仅针对有效采样点。')
print('按温度升序取首个可拟合根。耗油率单位 kg/(N·h)，单位推力单位 N/(kg/s)。')
