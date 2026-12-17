"""图-数一致性交叉校验：图上的数必须等于 design_point() 的数

为什么需要这一层：
    前面已经逐张看过图了，但"看着对"不等于"数对"。图和表是两条独立的调用链：
    表格是生成 docx 时现算的，图是出图函数自己再算一遍。只要有一条链用的参数
    不一样（比如某处漏传了配置、某个默认值被改），图和表就会悄悄对不上，
    而两边各自看着都"挺合理"。

校验原理（比对着图上的标记位置去核对更硬）：
    每一条扫描曲线，在"参数等于设计值"的那一点上，必须**正好落在设计点**。
    比如 T45 扫描里 T45=1801 K 那一点，F 必须是设计点的 F；
    Ma 扫描里 Ma=0.80 那一点、H 扫描里 H=11.34 km 那一点，同理。
    这条性质与扫描范围无关，只要扫描网格包含设计值就能精确验证。

跑法：
    python scripts/check_figdata.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import sensitivity, turbofan  # noqa: E402

TOL_F = 0.1      # 推力允许偏差 %（网格点若正好等于设计值，实际偏差应在 1e-9 量级）
TOL_SFC = 0.1

_fails = []
_oks = 0


def _near(a, b, tol):
    if a != a or b != b:          # NaN
        return False
    return abs(a - b) <= tol


def check_point(name, rows, key, target, dp):
    """在 rows 里找 key==target 的那一行，比对 F 与 sfc"""
    global _oks
    hit = None
    best = None
    for r in rows:
        if r.get(key) is None:
            continue
        d = abs(r[key] - target)
        if best is None or d < best[0]:
            best = (d, r)
        if d <= abs(target) * 1e-9 + 1e-12:
            hit = r
            break
    if hit is None:
        _fails.append(f"{name}: 扫描网格里没有 {key}={target} 这个点"
                      f"（最近的是 {best[1][key] if best else '无'}），无法做交叉校验")
        return
    f_err = abs(hit["F"] / dp["性能"]["F"] - 1.0) * 100.0
    s_err = abs(hit["sfc"] / dp["性能"]["sfc"] - 1.0) * 100.0
    ok = f_err <= TOL_F and s_err <= TOL_SFC
    mark = "OK " if ok else "FAIL"
    print(f"  [{mark}] {name:<22s} {key}={hit[key]:<8.4g} "
          f"F 偏差 {f_err:7.4f}%  sfc 偏差 {s_err:7.4f}%")
    if ok:
        _oks += 1
    else:
        _fails.append(f"{name}: F 偏差 {f_err:.3f}%、sfc 偏差 {s_err:.3f}%，超过 {TOL_F}%")


def main():
    dp = turbofan.design_point()
    c = dp["输入"]
    print("=" * 72)
    print("图-数交叉校验：各扫描曲线在设计参数处必须回落到设计点")
    print(f"设计点：F={dp['性能']['F']/1000:.3f} kN  sfc={dp['性能']['sfc']:.5f}"
          f"  B={c['B']:.3f}  T45={c['T45']:.0f} K  Ma={c['Ma0']:.2f}  H={c['H']:.2f} km")
    print("=" * 72)

    # fig09 速度特性：Ma=0.80 处
    check_point("图9 速度特性", sensitivity.sweep_Ma(), "Ma", c["Ma0"], dp)
    # fig10 高度特性：H=11.34 处
    check_point("图10 高度特性", sensitivity.sweep_H(), "H", c["H"], dp)
    # fig04/fig17 涵道比扫描：B=6.68 处
    check_point("图4 涵道比影响", sensitivity.sweep_B(), "B", c["B"], dp)
    # fig05 涡轮前温度扫描：T45=1801 处
    check_point("图5 涡轮前温度", sensitivity.sweep_T45(), "T45", c["T45"], dp)

    # 二维扫描：取设计值那一行/列再核一遍
    print("\n-- 二维网格（取设计值所在的那一格）--")
    global _oks
    fans, oprs, g = sensitivity.sweep_pressure_ratio()
    for j, op in enumerate(oprs):
        if abs(op - dp["性能"]["总增压比"]) / dp["性能"]["总增压比"] < 5e-3:
            # 找到 π_fan 最接近设计的列
            i = min(range(len(fans)), key=lambda k: abs(fans[k] - c["pi_fan"]))
            val = g[j][i]
            err = abs(val / dp["性能"]["sfc"] - 1.0) * 100.0
            mark = "OK " if err <= 2.0 else "FAIL"
            print(f"  [{mark}] 图6 压比热力图        π_fan={fans[i]:.2f} OPR={op:.1f} "
                  f"sfc 偏差 {err:7.3f}%（网格分辨率 OPR 步长较大，容差 2%）")
            if err <= 2.0:
                _oks += 1
            else:
                _fails.append(f"图6: 网格点在设计点附近偏差 {err:.2f}%")
            break

    print("\n" + "=" * 72)
    if _fails:
        print(f"发现问题 {len(_fails)} 项：")
        for f in _fails:
            print("  ✗", f)
    else:
        print(f"全部 {_oks} 项交叉校验通过——图上的数与 design_point() 一致")
    print("=" * 72)
    return 0 if not _fails else 1


if __name__ == "__main__":
    sys.exit(main())
