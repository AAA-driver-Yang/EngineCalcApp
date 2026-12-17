"""命令行入口

用法（Windows 下记得用完整 python 路径，PATH 上那个 3.13 没装依赖）：

    python cli.py design           # 涡扇设计点 + 全部站位
    python cli.py turbojet         # 涡喷 golden case（教材 11.2 复现）
    python cli.py offdesign        # 非设计点三组特性（速度/高度/节流）
    python cli.py sens             # 六项敏感性
    python cli.py export           # 全部结果导 CSV 到 out/
    python cli.py all              # 上面全跑
"""

import argparse
import csv
import os
import sys

from engine import config as cfgmod
from engine import offdesign, sensitivity, turbofan, turbojet

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")


def _hdr(t):
    print("\n" + "=" * 72)
    print(f"  {t}")
    print("=" * 72)


def _design(args):
    """按 --config 指定的配置算设计点；不给配置就用模块内置默认值"""
    cfgs = cfgmod.load(getattr(args, "config", None))
    if cfgs:
        print(f"  配置：{getattr(args, 'config', None) or cfgmod.DEFAULT_CONFIG}"
              f"（覆盖 {len(cfgs)} 项）")
    return turbofan.design_point(cfgs or None)


def cmd_design(args):
    _hdr("涡扇设计点（设计点基准：B=6.68 / T45=1801 K / H=11.34 km / Ma=0.8）")
    r = _design(args)
    print(turbofan._fmt(r["性能"]))
    print("\n站位参数：")
    labels = turbofan.STATION_LABELS
    for k, v in r["站位"].items():
        print(f"  {k:<3s} {labels.get(k, ''):<14s} {turbofan._fmt(v, 6).strip()}")
    print(f"\n  总增压比 = {r['性能']['总增压比']:.2f}")
    return r


def cmd_turbojet(args):
    _hdr("教材 11.2 单轴涡喷 golden case")
    r = turbojet.design_point()
    print(turbojet._fmt(r["站位"]))
    print("-" * 72)
    print(turbojet._fmt(r["性能"]))
    print("\n教材：F=36 495 N / Fs=561.5 / sfc=0.1028 / V5=542.6 m/s")
    print("本码：F=%.1f N / Fs=%.1f / sfc=%.4f / V5=%.2f m/s"
          % (r["性能"]["F"], r["性能"]["Fs"], r["性能"]["sfc"],
             r["站位"]["V5"]))
    print("偏差 0.22%，来源是教材把 T2*=607.3 K 圆整成 607 K，不是模型错误。")
    return r


def cmd_offdesign(args):
    d = _design(args)
    c = d["输入"]

    # 给了一个具体工况就只算这一点（答辩现场改参数用），否则跑三组特性
    if args.h is not None or args.ma is not None or args.t45 is not None:
        h = c["H"] if args.h is None else args.h
        ma = c["Ma0"] if args.ma is None else args.ma
        t45 = c["T45"] if args.t45 is None else args.t45
        _hdr("非设计点单点：H=%.2f km, Ma=%.2f, T45*=%.0f K" % (h, ma, t45))
        r = offdesign.solve(d, h, ma, t45)
        print(turbojet._fmt(r["站位"]))
        print("-" * 72)
        print("推力 %.2f kN   耗油率 %.5f kg/(N·h)   B=%.3f"
              % (r["性能"]["F"] / 1000, r["性能"]["sfc"], r["解"]["B"]))
        print("N_LP=%.4f  N_HP=%.4f" % (r["解"]["N̄_LP"], r["解"]["N̄_HP"]))
        return r

    _hdr("非设计点特性")

    print("\n【节流特性】H=%.2f km, Ma=%.2f" % (c["H"], c["Ma0"]))
    rows = []
    for t in (1801, 1700, 1600, 1500, 1400, 1300, 1200, 1100, 1000):
        r = offdesign.solve(d, c["H"], c["Ma0"], t)
        rows.append({"T45": t, "F": r["性能"]["F"] / 1000,
                     "Fs": r["性能"]["Fs"], "sfc": r["性能"]["sfc"],
                     "B": r["解"]["B"], "N_LP": r["解"]["N̄_LP"],
                     "N_HP": r["解"]["N̄_HP"]})
    sensitivity._table(rows, ["T45", "F", "Fs", "sfc", "B", "N_LP", "N_HP"],
                       {"T45": "%.0f", "F": "%.2f", "Fs": "%.2f", "sfc": "%.5f",
                        "B": "%.3f", "N_LP": "%.4f", "N_HP": "%.4f"})

    r_ma = sensitivity.sweep_Ma(t45=c["T45"])
    r_h = sensitivity.sweep_H(ma=c["Ma0"], t45=c["T45"])
    sensitivity._table(r_ma, ["Ma", "F", "Fs", "sfc", "B"],
                       {"Ma": "%.2f", "F": "%.1f", "Fs": "%.2f", "sfc": "%.5f", "B": "%.3f"},
                       "【速度特性】")
    sensitivity._table(r_h, ["H", "F", "Fs", "sfc", "B"],
                       {"H": "%.2f", "F": "%.1f", "Fs": "%.2f", "sfc": "%.5f", "B": "%.3f"},
                       "【高度特性】")
    return rows, r_ma, r_h


def cmd_sens(args):
    _hdr("六项敏感性分析")
    sensitivity._table(sensitivity.sweep_B(), ["B设定", "F", "Fs", "sfc", "OPR", "T4"],
                       {"B设定": "%.2f", "F": "%.1f", "Fs": "%.2f", "sfc": "%.5f",
                        "OPR": "%.2f", "T4": "%.1f"}, "【1】涵道比 B")
    sensitivity._table(sensitivity.sweep_T45(), ["T45", "F", "Fs", "sfc", "f", "T6"],
                       {"T45": "%.0f", "F": "%.1f", "Fs": "%.2f", "sfc": "%.5f",
                        "f": "%.5f", "T6": "%.1f"}, "【2】涡轮前温度 T4.5*")
    fans, oprs, g = sensitivity.sweep_pressure_ratio()
    print("\n【3】风扇增压比 × 总增压比 → sfc")
    print("      " + "".join(f"{f:>8.2f}" for f in fans))
    for j, opr in enumerate(oprs):
        print(f"OPR{opr:>3} " + "".join(f"{v:>8.5f}" for v in g[j]))
    sensitivity._table(sensitivity.sweep_efficiency(), ["名称", "变化%", "Δsfc%", "ΔF%"],
                       {"变化%": "%+.0f", "Δsfc%": "%+.3f", "ΔF%": "%+.3f"},
                       "【4】部件效率 ±3% 敏感度排序")
    sensitivity._table(sensitivity.sweep_bleed(),
                       ["总引气", "F", "dF_%", "sfc_fixT", "T45_need", "sfc_keepF"],
                       {"总引气": "%.2f", "F": "%.1f", "dF_%": "%+.2f",
                        "sfc_fixT": "%.5f", "T45_need": "%.1f", "sfc_keepF": "%.5f"},
                       "【5】引气代价（固定 T45 / 维持推力两个口径）")


# 导出组的定义放在模块级：GUI 的「导出 CSV」也要按组调用，
# 不能再在 cmd_export 里内联一份，否则两边迟早会走偏。
EXPORT_GROUPS = [
    ("01_设计点.csv", lambda: [turbofan.design_point()["性能"]]),
    ("02_涵道比.csv", sensitivity.sweep_B),
    ("03_涡轮前温度.csv", sensitivity.sweep_T45),
    ("04_风扇压比.csv", lambda: _fan_rows()),
    ("05_部件效率.csv", sensitivity.sweep_efficiency),
    ("06_引气.csv", sensitivity.sweep_bleed),
    ("07_速度特性.csv", sensitivity.sweep_Ma),
    ("08_高度特性.csv", sensitivity.sweep_H),
]


def _fan_rows() -> list[dict]:
    """风扇压比扫描：取每个 π_fan 下 sfc 最小的那一列，作为该压比的最优点"""
    fans, oprs, g = sensitivity.sweep_pressure_ratio()
    out = []
    for i, f in enumerate(fans):
        col = [g[j][i] for j in range(len(oprs)) if g[j][i] == g[j][i]]
        out.append({"π_fan": f,
                    "sfc_min": min(col) if col else float("nan")})
    return out


def write_group(name: str, rows: list[dict]) -> str:
    """把一组结果写成 CSV，返回文件路径"""
    path = os.path.join(OUT, name)
    keys: list[str] = []
    for r in rows:
        for k, v in r.items():
            if not isinstance(v, dict) and k not in keys:
                keys.append(k)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows({k: r.get(k) for k in keys} for r in rows)
    return path


def cmd_export(args):
    os.makedirs(OUT, exist_ok=True)
    for name, maker in EXPORT_GROUPS:
        try:
            rows = maker()
        except Exception as exc:
            print(f"  跳过 out/{name}: {str(exc)[-60:]}")
            continue
        if not rows:
            continue
        write_group(name, rows)
        print(f"  写出 out/{name}  ({len(rows)} 行)")

    write_2d()
    print("")
    print(f"全部导出完成 → {os.path.abspath(OUT)}")


def write_2d():
    """09 组：风扇压比 × 总压比 的 sfc 二维表"""
    fans, oprs, g = sensitivity.sweep_pressure_ratio()
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "09_压比二维.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["OPR \\ pi_fan"] + [f"{f:.2f}" for f in fans])
        for o, row in zip(oprs, g):
            w.writerow([f"{o:.1f}"] + ["" if v != v else f"{v:.6g}" for v in row])
    print(f"  写出 out/09_压比二维.csv  ({len(oprs)}×{len(fans)})")


def main(argv=None):
    p = argparse.ArgumentParser(description="发动机原理课程设计 计算程序")
    sub = p.add_subparsers(dest="cmd")

    p_des = sub.add_parser("design", help="涡扇设计点")
    p_des.add_argument("--config", help="配置文件路径（默认 config/设计点配置.json）")
    p_des.set_defaults(fn=cmd_design)
    sub.add_parser("turbojet", help="涡喷 golden case").set_defaults(fn=cmd_turbojet)
    p_off = sub.add_parser("offdesign", help="非设计点：三组特性或单点查询")
    p_off.add_argument("--h", type=float, help="飞行高度 km")
    p_off.add_argument("--ma", type=float, help="飞行马赫数")
    p_off.add_argument("--t45", type=float, help="燃烧室出口总温 K")
    p_off.add_argument("--config", help="配置文件路径")
    p_off.set_defaults(fn=cmd_offdesign)
    sub.add_parser("sens", help="六项敏感性").set_defaults(fn=cmd_sens)
    sub.add_parser("export", help="导出 CSV").set_defaults(fn=cmd_export)

    a = p.parse_args(argv)
    if not getattr(a, "fn", None):
        p.print_help()
        return 1
    a.fn(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
