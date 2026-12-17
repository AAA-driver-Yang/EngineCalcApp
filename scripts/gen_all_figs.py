"""全量重画所有图，并打印每张的耗时和关键数值

自检用：保证 out/figs 下的图全部来自当前代码与当前设计点，
不会出现「代码改了但图还是旧的」这种最容易骗过眼睛的情况。
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import turbofan  # noqa: E402
from plots import figures_core as C  # noqa: E402
from plots import figures_extra as E  # noqa: E402

ALL = [
    C.fig01_ts, C.fig02_stations, C.fig03_golden, C.fig04_bleed_ratio,
    C.fig05_t45, C.fig06_pressure_map, C.fig07_eff, C.fig08_bleed,
    C.fig09_mach, C.fig09b_speed_thrust, C.fig10_alt,
    E.fig11_throttle, E.fig12_speed, E.fig13_b_bypass, E.fig14_compressor_map,
    E.fig15_b_t45, E.fig16_envelope, E.fig16b_specific_thrust,
    E.fig17_thrust_split, E.fig18_fs_sfc, E.fig19_compare, E.fig20_tornado,
    E.fig21_exhaust_mode, E.fig22_throttle,
]

if __name__ == "__main__":
    turbofan.set_active_config(None)      # 一律用默认设计点，避免残留上一次的覆盖
    d = turbofan.design_point()
    p = d["性能"]
    print(f"基准设计点: B={d['输入']['B']:.2f} T45={d['输入']['T45']:.0f}K "
          f"OPR={p['总增压比']:.2f} F={p['F']/1000:.2f}kN sfc={p['sfc']:.5f}",
          flush=True)
    bad = []
    t_all = time.time()
    for fn in ALL:
        t0 = time.time()
        try:
            path = fn()
            print(f"  OK   {os.path.basename(path):<32s} {time.time()-t0:5.1f}s",
                  flush=True)
        except Exception as ex:
            bad.append((fn.__name__, str(ex)[:80]))
            print(f"  FAIL {fn.__name__:<28s} {str(ex)[:70]}", flush=True)
    print(f"合计 {time.time()-t_all:.1f}s，失败 {len(bad)} 张", flush=True)
