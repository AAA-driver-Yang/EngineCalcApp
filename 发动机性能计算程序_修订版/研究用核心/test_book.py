# -*- coding: utf-8 -*-
"""教材 11.2 单轴涡喷算例校核（可直接运行，不依赖本机绝对路径）

运行：python test_book.py
输出：参考值、计算值、偏差表，可重复执行
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core2
import core

BOOK = dict(H=0.0, Ma=0.0, B=0.0, pi_fan=1.0, pi_lpc=1.0, pi_hpc=8.75,
            T4=1188.0, sig_i=1.0, sig_b=0.905, eta_b=0.97,
            eta_fan=1.0, eta_lpc=1.0, eta_hpc=0.775,
            eta_hpt=0.874, eta_lpt=1.0, eta_hpm=0.97, eta_lpm=1.0,
            eta_mp=1.0, ct0=0.0, d1=0.0, d2=0.0, beta=0.03,
            sig_byp=1.0, sig_e=0.93, sig_e2=0.93, qm=64.86)

# 教材 11.2 给出的参考值（地面静止，单轴涡喷）
REF = [
    ('压气机出口总温 T3*', 607.0, 'K'),
    ('涡轮出口总温 T45*', 899.0, 'K'),
    ('喷管出口速度 V9', 542.6, 'm/s'),
    ('单位推力 Fs', 561.5, 'N/(kg/s)'),
    ('单位耗油率 sfc', 0.1028, 'kg/(N·h)'),
]

KEYS = ['T3', 'T45', 'V9', 'Fs', 'sfc']


def main():
    for title, model in [('定比热容主程序', core), ('变比热容研究版', core2)]:
        result = model.run_point(dict(model.default_params(), **BOOK))
        print(f'教材 11.2 地面静止涡喷算例 · {title}')
        print('项目 | 教材值 | 计算值 | 相对偏差')
        deviations = {}
        for (name, ref, unit), key in zip(REF, KEYS):
            value = result[key]
            dev = (value / ref - 1) * 100
            deviations[name] = abs(dev)
            print(f'{name} ({unit}) | {ref:.5f} | {value:.5f} | {dev:+.2f}%')
        worst = max(deviations, key=deviations.get)
        print(f'最大绝对偏差为{worst} {deviations[worst]:.2f}%\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
