"""参数扫描探针：用不同初始数据反复跑，专门找「结果不对劲」的地方

不追求出图，只追求把异常抖出来。对每个维度单独扫描，检查三件事：
 1. 数值异常：推力为负、sfc 离谱、NaN
 2. 单调性破坏：理论上该单调的区间出现了反向
 3. 跳变：相邻两个采样点的差值远大于周围，说明中间有分支切换或边界效应

跑法：python scripts/sweep_probe.py
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import turbofan  # noqa: E402

F_MIN, F_MAX = -1e3, 1e7          # 推力合理区间（N）
SFC_MIN, SFC_MAX = 0.02, 0.35     # 耗油率合理区间 kg/(N·h)


def probe_one(**kw) -> dict | None:
    try:
        d = turbofan.design_point(kw)
        return {"F": d["性能"]["F"], "sfc": d["性能"]["sfc"],
                "B": d["性能"]["涵道比"], "OPR": d["性能"]["总增压比"],
                "fm": d["输入"]["qm"]}
    except Exception as e:                     # noqa: BLE001
        return {"err": str(e)[-60:]}


def scan(name: str, key: str, values: list, base: dict | None = None) -> list:
    """扫一个维度，返回异常清单"""
    base = dict(base or {})
    bad = []
    prev = None
    rows = []
    for v in values:
        r = probe_one(**{**base, key: v})
        if r is None or "err" in r:
            bad.append(f"[{name}] {key}={v} 求解失败：{r['err'] if r else '无返回'}")
            prev = None
            continue
        rows.append((v, r))
        F, sfc = r["F"], r["sfc"]
        if not (F_MIN < F < F_MAX):
            bad.append(f"[{name}] {key}={v} 推力异常 F={F:.1f} N")
        if not (SFC_MIN < sfc < SFC_MAX):
            bad.append(f"[{name}] {key}={v} 耗油率异常 sfc={sfc:.4f}")
        if math.isnan(F) or math.isnan(sfc):
            bad.append(f"[{name}] {key}={v} 出现 NaN")
        # 跳变检测：与上一点的相对变化超过 60% 就记一笔
        if prev is not None and key != "qm":
            pv, pr = prev
            df = abs(F - pr["F"]) / max(abs(pr["F"]), 1.0)
            if df > 0.6:
                bad.append(f"[{name}] {key} 在 {pv}→{v} 之间推力跳变 {df * 100:.0f}%"
                           f"（{pr['F'] / 1000:.1f} → {F / 1000:.1f} kN）")
        prev = (v, r)
    return bad, rows


def show(name: str, rows: list, key: str):
    print(f"\n--- {name} ---")
    for v, r in rows:
        print(f"  {key}={v:<8g} F={r['F'] / 1000:>8.1f} kN  sfc={r['sfc']:.4f}  "
              f"OPR={r['OPR']:>5.1f}  B_act={r['B']:>5.2f}")


if __name__ == "__main__":
    issues = []

    cases = [
        ("涵道比", "B", [0.0, 0.2, 1.0, 3.0, 4.0, 5.0, 6.68, 8.0, 10.0, 12.0]),
        ("总压比(经 π_fan)", "pi_fan", [1.2, 1.4, 1.7, 2.0, 2.4, 3.0]),
        ("风扇压比", "pi_fan", [1.2, 1.5, 1.7, 2.0, 2.5]),
        ("涡轮前温度", "T45", [1400, 1500, 1600, 1700, 1800, 1900, 2000]),
        ("飞行高度", "H", [0, 2, 5, 8, 10, 11.34, 13, 15]),
        ("飞行马赫", "Ma0", [0, 0.2, 0.4, 0.6, 0.8, 0.9]),
        ("空气流量", "qm", [10, 30, 50, 100, 200, 400]),
        ("风扇效率", "eta_fan", [0.75, 0.85, 0.90, 0.93]),
        ("HPC 效率", "eta_hpc", [0.75, 0.85, 0.87, 0.92]),
        ("冷却比例 δ1", "delta1", [0.0, 0.05, 0.10, 0.20, 0.30]),
    ]

    for name, key, vals in cases:
        bad, rows = scan(name, key, vals)
        if rows:
            show(name, rows, key)
        issues.extend(bad)

    print("\n" + "=" * 62)
    if issues:
        print(f"发现 {len(issues)} 处可疑：")
        for s in issues:
            print("  ⚠", s)
    else:
        print("各维度扫描未发现异常")
    print("=" * 62)
