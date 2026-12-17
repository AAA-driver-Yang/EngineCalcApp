# -*- coding: utf-8 -*-
"""软件用图表：根据计算结果返回 PIL.Image（不落盘）

曲线按计算模式分段，失败点两侧断开。
"""
from itertools import groupby
from PIL import ImageDraw
import plotlib as P
from plotlib import (Plot, new_canvas, font, PX, SS,
                     C_BLUE, C_RED, C_GREEN, C_ORANGE, C_PURPLE, C_GRAY)

W2, H2 = 15.0, 11.2
W1, H1 = 15.0, 8.6


def _segments(plot, recs, key, color, marker, y2=False, scale=1):
    def mode(rec):
        return rec['r'].get('mode', 'sweep') if rec['ok'] else None

    for kind, group in groupby(recs, mode):
        if kind is None:
            continue
        points = list(group)
        symbol = {'area_only': '^', 'approx': 'D'}.get(kind, marker)
        plot.line([r['x'] for r in points], [r['r'][key] * scale for r in points],
                  color=color, marker=symbol, y2=y2)


def _note(draw, img_w, y_cm, text):
    f = font(6.6)
    w = draw.textlength(text, font=f)
    draw.text(((img_w * PX * SS - w) / 2, y_cm * PX * SS), text, font=f, fill=(90, 90, 90))


def _two_panel(res, kind):
    recs = res['speed'] if kind == 'speed' else res['alt']
    d0 = res['design']
    valid = [r for r in recs if r['ok']]
    xs = [r['x'] for r in valid]
    F = [r['r']['THRUST'] / 1000 for r in valid]
    Fs = [r['r']['Fs'] for r in valid]
    sfc = [r['r']['sfc'] for r in valid]
    ma = [r['r']['m_all'] for r in valid]
    if len(set(xs)) < 2:
        img = new_canvas(W2, H2)
        d = ImageDraw.Draw(img)
        _note(d, W2, H2 / 2 - 0.3, '有效采样点不足两个，无法绘制曲线')
        return img

    if kind == 'speed':
        xlabel = '飞行马赫数 Ma0'
        title = '速度特性（H = %.2f km）' % d0['H']
        vline = d0['Ma']
    else:
        xlabel = '飞行高度 H / km'
        title = '高度特性（Ma0 = %.2f）' % d0['Ma']
        vline = d0['H']

    img = new_canvas(W2, H2)
    _flo = 0.0 if kind == 'alt' else min(F) * 0.92
    _fhi = max(F) * (1.10 if kind == 'alt' else 1.06)
    pl = Plot(W2, H2, (2.0, 0.78, 13.0, 4.95), min(xs), max(xs), _flo, _fhi,
              '', '推力 F / kN', title, base=img, xtick_labels=False)
    lo, hi = min(Fs), max(Fs)
    pad = (hi - lo) * 0.12 or 1
    pl.add_y2(lo - pad, hi + pad, '单位推力 Fs / N/(kg/s)', color=C_RED)
    pl.axes()
    _segments(pl, recs, 'THRUST', C_BLUE, 'o', scale=0.001)
    _segments(pl, recs, 'Fs', C_RED, 's', y2=True)
    pl.legend([('推力 F', C_BLUE, 'o'), ('单位推力 Fs', C_RED, 's')], loc='auto')

    lo2, hi2 = min(sfc), max(sfc)
    pad = (hi2 - lo2) * 0.15 or 1e-4
    pl2 = Plot(W2, H2, (2.0, 6.15, 13.0, 9.75), min(xs), max(xs), lo2 - pad, hi2 + pad,
               xlabel, '单位耗油率 sfc / kg/(N·h)', base=img)
    a, b = min(ma), max(ma)
    pa = (b - a) * 0.15 or 1
    pl2.add_y2(a - pa, b + pa, '空气流量 qm / kg/s', color=C_PURPLE)
    pl2.axes()
    _segments(pl2, recs, 'sfc', C_GREEN, 'o')
    _segments(pl2, recs, 'm_all', C_PURPLE, 's', y2=True)
    pl2.legend([('单位耗油率 sfc', C_GREEN, 'o'), ('空气流量 qm', C_PURPLE, 's')], loc='auto')
    if vline is not None and min(xs) <= vline <= max(xs):
        pl2.vline(vline, color=C_GRAY)
    d = ImageDraw.Draw(img)
    modes = [r['r']['mode'] for r in valid]
    labels = {'matched': '三变量经验匹配', 'single': '无外涵',
              'area_only': '△ 仅匹配面积', 'approx': '◇ 固定涵道比'}
    parts = [f'{label} {modes.count(key)} 点' for key, label in labels.items() if key in modes]
    if len(valid) < len(recs):
        parts.append(f'不可行 {len(recs) - len(valid)} 点')
    _note(d, W2, H2 - 0.62, '，'.join(parts))
    return img


def chart_speed(res):
    return _two_panel(res, 'speed')


def chart_alt(res):
    return _two_panel(res, 'alt')


def _sweep(title, recs, xlabel, vline=None):
    valid = [r for r in recs if r['ok']]
    xs = [r['x'] for r in valid]
    sfc = [r['r']['sfc'] for r in valid]
    Fs = [r['r']['Fs'] for r in valid]
    if len(set(xs)) < 2:
        img = new_canvas(W1, H1)
        d = ImageDraw.Draw(img)
        _note(d, W1, H1 / 2 - 0.3, '有效横坐标不足两个，无法绘制曲线')
        return img
    img = new_canvas(W1, H1)
    lo, hi = min(sfc), max(sfc)
    pad = (hi - lo) * 0.14 or 1e-4
    pl = Plot(W1, H1, (2.0, 0.78, 13.0, 7.35), min(xs), max(xs), lo - pad, hi + pad,
              xlabel, '单位耗油率 sfc / kg/(N·h)', title, base=img)
    a, b = min(Fs), max(Fs)
    pa = (b - a) * 0.14 or 1
    pl.add_y2(a - pa, b + pa, '单位推力 Fs / N/(kg/s)', color=C_RED)
    pl.axes()
    _segments(pl, recs, 'sfc', C_GREEN, 'o')
    _segments(pl, recs, 'Fs', C_RED, 's', y2=True)
    leg = [('单位耗油率 sfc', C_GREEN, 'o'), ('单位推力 Fs', C_RED, 's')]
    failed = [r['x'] for r in recs if not r['ok']]
    if failed:
        leg.append((f'不可行 {len(failed)} 点', (170, 170, 170), 'x'))
    pl.legend(leg, loc='auto')
    if vline is not None and min(xs) <= vline <= max(xs):
        pl.vline(vline, color=C_GRAY)
    return img


def chart_B(res):
    return _sweep('涵道比的影响', res['sweep_B'], '涵道比 B', vline=res['design']['B'])


def chart_T4(res):
    return _sweep('涡轮前温度的影响', res['sweep_T4'], '涡轮前温度 T4* / K',
                  vline=res['design']['T4'])


def chart_opr(res):
    return _sweep('总增压比的影响', res['sweep_opr'], '总增压比 πΣ',
                  vline=res['design']['pi_total'])


def chart_pf(res):
    return _sweep('风扇增压比的影响（总增压比不变）', res['sweep_pf'],
                  '风扇增压比 π_fan', vline=res['params']['pi_fan'])


def chart_beta(res):
    return _sweep('飞机引气量的影响', res['sweep_beta'], '飞机引气比例 β / %',
                  vline=res['params']['beta'] * 100.0)


def chart_eff(res):
    items = sorted([(e['name'], e['dsfc']) for e in res['eff'] if e.get('ok')],
                   key=lambda t: t[1])
    if not items:
        img = new_canvas(14.0, 7.0)
        d = ImageDraw.Draw(img)
        _note(d, 14.0, 3.2, '所有效率都已接近上限，无法做 +1 个百分点扰动')
        return img
    w, h = 14.0, 7.0
    img = new_canvas(w, h)
    d = ImageDraw.Draw(img)
    x0, x1 = 4.4 * PX * SS, (w - 1.0) * PX * SS
    top, bot = 0.85 * PX * SS, (h - 1.30) * PX * SS
    vmax = max(abs(v) for _, v in items) * 1.25 or 1e-4
    lo = -vmax
    ft = font(7.4)

    def X(v):
        return x0 + (v - lo) / (vmax - lo) * (x1 - x0)

    ticks, step = P.nice_ticks(lo, vmax, 6)
    lw = max(2, int(0.8 * PX * SS / 72 * 2.54))
    for t in ticks:
        xx = X(t)
        d.line([(xx, top), (xx, bot)], fill=(214, 219, 226),
               width=max(1, int(0.3 * PX * SS / 72 * 2.54)))
        s = P.fmt_num(t, step)
        tw = d.textlength(s, font=ft)
        d.text((xx - tw / 2, bot + 0.10 * PX * SS), s, font=ft, fill=(55, 55, 55))
    d.line([(x0, top), (x0, bot)], fill=(55, 55, 55), width=lw)
    d.line([(x0, bot), (x1, bot)], fill=(55, 55, 55), width=lw)
    fb = font(8.4)
    lbl = '效率提高 1 个百分点引起的 sfc 相对变化 / %'
    d.text(((x0 + x1) / 2 - d.textlength(lbl, font=fb) / 2, bot + 0.48 * PX * SS), lbl,
           font=fb, fill=(55, 55, 55))
    ftitle = font(9.6, True)
    s = '各部件效率对耗油率的影响（固定输入，非等推力）'
    d.text(((x0 + x1) / 2 - d.textlength(s, font=ftitle) / 2, 0.12 * PX * SS), s,
           font=ftitle, fill=(15, 15, 15))
    n = len(items)
    gap = (bot - top) / n
    bh = gap * 0.52
    for i, (lab, v) in enumerate(items):
        cy = top + gap * (i + 0.5)
        xa, xb = sorted([X(0), X(v)])
        d.rectangle([xa, cy - bh / 2, xb, cy + bh / 2], fill=C_BLUE)
        t = '%.3f' % v
        d.text((X(v) - d.textlength(t, font=ft) - 0.10 * PX * SS, cy - ft.size * 0.52),
               t, font=ft, fill=(35, 35, 35))
        d.text((x0 - 0.18 * PX * SS - d.textlength(lab, font=ft), cy - ft.size * 0.52),
               lab, font=ft, fill=(30, 30, 30))
    d.line([(X(0), top), (X(0), bot)], fill=(55, 55, 55), width=lw)
    return img


CHARTS = [
    ('速度特性', chart_speed),
    ('高度特性', chart_alt),
    ('涵道比影响', chart_B),
    ('涡轮前温度影响', chart_T4),
    ('总增压比影响', chart_opr),
    ('风扇增压比影响', chart_pf),
    ('部件效率影响', chart_eff),
    ('飞机引气影响', chart_beta),
]
