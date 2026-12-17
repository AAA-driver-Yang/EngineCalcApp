"""随机撒点找异常：在合理参数范围内随机取工况，统计输出里有没有不合理的数

目的不是验证已知的边界，而是「蒙着眼睛找」——人手动扫参数时总会沿着
自己熟悉的维度走，随机撒点能把没想到的组合暴露出来。之前就是这么撞出
「冷却气比被冷却的燃气还热」这个问题的。

判据（出现任何一条都记为异常）：
    - 抛异常（求解失败）
    - 推力 ≤ 0
    - 耗油率 ≤ 0 或 > 0.3 kg/(N·h)（真实发动机 0.03~0.12）
    - 燃油流量 > 空气流量（油气比 > 1，物理不可能）
    - 压气机段温度倒退 / 涡轮段温度回升
    - 站位出现非正温压
    - 模型自己返回的 warnings

跑法：python scripts/random_scan.py [组数]
"""

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import turbofan  # noqa: E402

SEED = 20261213

RANGES = {
    "B": (0.0, 14.0),
    "T45": (1200.0, 2100.0),
    "pi_fan": (1.2, 2.2),
    "pi_bp": (1.2, 2.2),
    "pi_hpc": (5.0, 25.0),
    "H": (0.0, 16.0),
    "Ma0": (0.0, 1.5),
    "qm": (10.0, 200.0),
    "eta_fan": (0.75, 0.93),
    "eta_hpc": (0.75, 0.92),
    "eta_HPT": (0.80, 0.93),
    "delta1": (0.0, 0.25),
    "delta2": (0.0, 0.15),
}


def check(d: dict) -> list[str]:
    """返回这个解上的所有可疑之处"""
    bad = []
    p, st, inp = d["性能"], d["站位"], d["输入"]
    if not math.isfinite(p["F"]) or p["F"] <= 0:
        bad.append(f"推力非正: {p['F']:.3g}")
    sfc = p["sfc"]
    if not math.isfinite(sfc) or sfc <= 0 or sfc > 0.30:
        bad.append(f"耗油率离谱: {sfc:.4g}")
    if p["燃油流量"] > inp["qm"]:
        bad.append(f"油气比>1（燃油 {p['燃油流量']:.1f} > 空气 {inp['qm']:.1f}）")

    ts = [st[k]["T*"] for k in ("2", "22", "3", "4")]
    for a, b in zip(ts, ts[1:]):
        if b < a - 1e-6:
            bad.append(f"压气机段温度倒退 {a:.0f}→{b:.0f}")
            break

    ts = [st[k]["T*"] for k in ("45", "4a", "5", "4c", "6")]
    for a, b in zip(ts, ts[1:]):
        if b > a + 1e-6:
            bad.append(f"涡轮段温度回升 {a:.0f}→{b:.0f}")
            break

    for k, v in st.items():
        if v["T*"] <= 0 or v["p*"] <= 0:
            bad.append(f"站位 {k} 非正温压 T={v['T*']:.0f} p={v['p*']:.0f}")
            break

    bad.extend(f"警告: {w}" for w in d.get("警告", []))
    return bad


def main(n: int = 1000):
    rnd = random.Random(SEED)
    cfgs = [{k: rnd.uniform(*v) for k, v in RANGES.items()} for _ in range(n)]

    bad_flags: list[bool] = []      # 每组的「有问题」标记（崩溃或可疑都算）
    reasons: dict[str, int] = {}
    fails = anoms = ok = 0
    for cfg in cfgs:
        try:
            d = turbofan.design_point(cfg)
        except Exception:
            fails += 1
            bad_flags.append(True)
            reasons["求解失败"] = reasons.get("求解失败", 0) + 1
            continue
        bad = check(d)
        if bad:
            anoms += 1
            bad_flags.append(True)
            for b in bad:
                key = b.split(":")[0].split("（")[0].strip()
                reasons[key] = reasons.get(key, 0) + 1
        else:
            ok += 1
            bad_flags.append(False)

    print(f"随机撒点 {n} 组（种子 {SEED}）")
    print(f"  正常     {ok}  ({ok / n * 100:.0f}%)")
    print(f"  求解失败 {fails}  ({fails / n * 100:.0f}%)")
    print(f"  数值可疑 {anoms}  ({anoms / n * 100:.0f}%)")

    print("\n问题类型分布（一个解可能同时命中多条）：")
    for k, v in sorted(reasons.items(), key=lambda t: -t[1])[:10]:
        print(f"  {k:<28s} {v:4d}")

    print("\n按参数分档的问题率（区间为四分位）：")
    total_rate = sum(bad_flags) / n * 100
    print(f"  {'参数':<9s}" + "".join(f"{'档' + str(i + 1):>22s}" for i in range(4)))
    for key, (lo_r, hi_r) in RANGES.items():
        vals = sorted(c[key] for c in cfgs)
        edges = [lo_r] + [vals[int(n * q)] for q in (0.25, 0.50, 0.75)] + [hi_r]
        cells = []
        for i in range(4):
            a, b = edges[i], edges[i + 1]
            idx = [j for j, c in enumerate(cfgs) if a <= c[key] <= b]
            if not idx:
                cells.append(f"{'—':>22s}")
                continue
            rate = sum(bad_flags[j] for j in idx) / len(idx) * 100
            cells.append(f"{a:6.2f}~{b:6.2f} {rate:3.0f}%")
        print(f"  {key:<9s}" + "".join(cells))
    print(f"\n  整体问题率 {total_rate:.0f}%")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1000)
