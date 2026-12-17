"""全量逻辑自检：把每一条物理守恒和每一项接口约定都当场验一遍

跑法：
    python scripts/selfcheck.py

这个脚本不是为了替代单元测试，而是回答一个更基础的问题：
「这套模型从头到尾到底有没有自洽的地方」。
它按物理链条顺序检查，任何一项不过都会打印出具体差多少。
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import gases, offdesign, turbofan  # noqa: E402

OK, BAD = "  [OK] ", "  [!!] "
fail = []


def check(name, ok, detail=""):
    print((OK if ok else BAD) + name + (("  " + detail) if detail else ""))
    if not ok:
        fail.append(name)


def rel(a, b):
    return abs(a - b) / max(abs(b), 1e-12)


print("=" * 74)
print("一、设计点：质量守恒")
print("=" * 74)

d = turbofan.design_point()
c = d["输入"]
st = d["站位"]
p = d["性能"]
qz = d["喷管"]

qm = c["qm"]
B = p["涵道比"]
f = p["f"]
d1, d2, beta = c["delta1"], c["delta2"], c["beta_bleed"]
cf = 1.0 - d1 - d2 - beta          # 进燃烧室的空气份额

core_out = qz["内涵排气流量"]
bp_out = qz["外涵排气流量"]

check("外涵流量 = B × 内涵流量",
      rel(bp_out, B * qm) < 1e-9, f"{bp_out:.4f} vs {B*qm:.4f}")
# 内涵排气的质量守恒：进气 + 燃油 − 飞机引气。
# 注意 δ1、δ2 的冷却气不是「走掉」，它们是在涡轮里绕一圈最后仍从内涵喷管排出，
# 所以不能从排气里扣掉——只有 β 是真正被飞机拿走的。
check("内涵排气 = 进气 + 燃油 − 引气 β·qm",
      rel(core_out, qm + p["燃油流量"] - beta * qm) < 1e-6,
      f"{core_out:.4f} vs {qm + p['燃油流量'] - beta*qm:.4f}")

# 站位流量链条：100 → 86.7(燃烧室出) → 96.7(导向器后) → 101.7(LPT进)
m45 = st["45"]["qm"]
m4a = st["4a"]["qm"]
m4c = st["4c"]["qm"]
check("45 站 = qm·cf·(1+f)",
      rel(m45, qm * cf * (1 + f)) < 1e-9, f"{m45:.2f}")
check("4a 站 = 45 站 + δ1·qm",
      rel(m4a, m45 + d1 * qm) < 1e-9, f"{m4a:.2f} vs {m45+d1*qm:.2f}")
check("4c 站 = 4a 站 + δ2·qm",
      rel(m4c, m4a + d2 * qm) < 1e-9, f"{m4c:.2f} vs {m4a+d2*qm:.2f}")
check("6 站 = 4c 站", rel(st["6"]["qm"], m4c) < 1e-9)

print()
print("=" * 74)
print("二、设计点：能量与推力")
print("=" * 74)

# 高压轴：HPT 输出功 = HPC 耗功 / 机械效率
w_hpt_out = gases.CP_GAS * (m4a / qm) * p["ΔT_HPT"]
check("高压轴功率平衡  cp_g·f4a·ΔT_HPT ≈ w_hpc/η_m",
      rel(w_hpt_out, p["高压压气机耗功"] / c["eta_mhp"]) < 1e-6,
      f"{w_hpt_out:.3f} vs {p['高压压气机耗功']/c['eta_mhp']:.3f} kJ/kg")

# 低压轴
w_lpt_out = gases.CP_GAS * (m4c / qm) * p["ΔT_LPT"]
check("低压轴功率平衡  cp_g·f4c·ΔT_LPT ≈ w_lp/η_mlp",
      rel(w_lpt_out, p["低压涡轮功需求"] / c["eta_mlp"]) < 1e-6,
      f"{w_lpt_out:.3f} vs {p['低压涡轮功需求']/c['eta_mlp']:.3f} kJ/kg")

# 推力分解
check("总推力 = 内涵 + 外涵",
      rel(p["F"], p["F_内涵"] + p["F_外涵"]) < 1e-9,
      f"{p['F']/1000:.3f} kN = {p['F_内涵']/1000:.3f} + {p['F_外涵']/1000:.3f}")

check("单位推力(总) = F / 总空气流量",
      rel(p["Fs_总"], p["F"] / (qm * (1 + B))) < 1e-9, f"{p['Fs_总']:.2f}")
check("单位推力(内涵) = F / 内涵流量",
      rel(p["Fs_内涵"], p["F"] / qm) < 1e-9, f"{p['Fs_内涵']:.2f}")

# sfc 口径：扣掉去冷却的燃油份额
sfc_expect = 3600.0 * f * cf / p["Fs_内涵"]
check("耗油率 = 3600·f·cf / Fs(内涵)",
      rel(p["sfc"], sfc_expect) < 1e-9,
      f"{p['sfc']:.5f} vs {sfc_expect:.5f}")

# 燃油流量
check("燃油流量 = f·qm·cf",
      rel(p["燃油流量"], f * qm * cf) < 1e-9, f"{p['燃油流量']:.4f} kg/s")

print()
print("=" * 74)
print("三、站位物理量单调性与范围")
print("=" * 74)

check("压气机流程 T* 单调升：2 < 22 < 3 < 4",
      st["2"]["T*"] < st["22"]["T*"] < st["3"]["T*"] < st["4"]["T*"],
      f"{st['2']['T*']:.1f} < {st['22']['T*']:.1f} < {st['3']['T*']:.1f} < {st['4']['T*']:.1f}")
check("燃烧室温升为正：4 < 45",
      st["4"]["T*"] < st["45"]["T*"], f"{st['4']['T*']:.1f} < {st['45']['T*']:.1f}")
check("涡轮膨胀 T* 单调降：45 > 4a ≥ 5 > 4c > 6",
      st["45"]["T*"] > st["4a"]["T*"] >= st["5"]["T*"] >= st["4c"]["T*"] > st["6"]["T*"],
      f"{st['45']['T*']:.1f} > {st['4a']['T*']:.1f} ≥ {st['5']['T*']:.1f} ≥ "
      f"{st['4c']['T*']:.1f} > {st['6']['T*']:.1f}")
check("压力全程下降（除压气机）：4 > 45 > 5 > 6",
      st["4"]["p*"] > st["45"]["p*"] > st["5"]["p*"] > st["6"]["p*"])
check("总增压比 = π_fan·π_bp·π_hpc",
      rel(p["总增压比"], c["pi_fan"] * c["pi_bp"] * c["pi_hpc"]) < 1e-9,
      f"{p['总增压比']:.2f}")
check("p4*/p2* ≈ 总增压比（含损失）",
      rel(st["4"]["p*"] / st["2"]["p*"], p["总增压比"]) < 0.06,
      f"{st['4']['p*']/st['2']['p*']:.2f} vs {p['总增压比']:.2f}")
check("喷口速度在合理范围 200~700 m/s",
      200 < qz["内涵"]["V"] < 700, f"V9={qz['内涵']['V']:.1f} m/s")
check("耗油率在 0.05~0.20 之间（民用涡扇量级）",
      0.05 < p["sfc"] < 0.20, f"{p['sfc']:.4f}")
check("单位推力在 100~300 之间", 100 < p["Fs_总"] < 300, f"{p['Fs_总']:.1f}")

print()
print("=" * 74)
print("四、非设计点回代设计点")
print("=" * 74)

r = offdesign.solve(d, c["H"], c["Ma0"], c["T45"])
check("N̄_LP = 1", abs(r["解"]["N̄_LP"] - 1) < 1e-5, f"{r['解']['N̄_LP']:.8f}")
check("N̄_HP = 1", abs(r["解"]["N̄_HP"] - 1) < 1e-5, f"{r['解']['N̄_HP']:.8f}")
check("涵道比回代", rel(r["解"]["B"], B) < 1e-6, f"{r['解']['B']:.6f}")
check("推力回代", rel(r["性能"]["F"], p["F"]) < 1e-6,
      f"{r['性能']['F']:.3f} vs {p['F']:.3f}")
check("耗油率回代", rel(r["性能"]["sfc"], p["sfc"]) < 1e-6,
      f"{r['性能']['sfc']:.6f} vs {p['sfc']:.6f}")

print()
print("=" * 74)
print("五、二维扫描网格索引方向")
print("=" * 74)


def grid_probe():
    """验证 G[j][i] 确实是 (y=ys[j], x=xs[i])，不是转置

    这是热力图最容易错的一处：G 的形状对、但行列为 (x, y) 时会整张图转置，
    而图上看起来「也像那么回事」，很难靠肉眼发现。
    """
    from plots import figures_extra as E
    import numpy as np
    xs = [4.0, 6.0]
    ys = [1500, 1800]
    G = E._grid2d("B", xs, "T45", ys)
    ok = True
    detail = []
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            # 注意：这里原来写的是 cfg["b_d"]。设计点的配置键是 "B"，
            # "b_d" 根本不存在，被 design_point 静默忽略——
            # 于是自检两边都在用默认 B，怎么比都「一致」，等于什么都没验。
            # 自检本身带 bug，比被测代码带 bug 更危险。
            expect = turbofan.design_point({"B": x, "T45": y})["性能"]["sfc"]
            if rel(G[j][i], expect) > 1e-9:
                ok = False
            detail.append(f"G[{j}][{i}](B={x},T45={y})")
    return ok, " ".join(detail[:2]) + " …"


ok_g, det_g = grid_probe()
check("G[j][i] 对应 (y=ys[j], x=xs[i])", ok_g, det_g)

print()
print("=" * 74)
if fail:
    print(f"未通过 {len(fail)} 项：" + "、".join(fail))
    sys.exit(1)
print("全部自检通过")
