"""批量生成新增的包线热力图与节流特性图（带计时）

跑法：
    python scripts/gen_figs.py

包线扫描是 19×31=589 个工况点，其中不少点要做降额二分，
单张图可能要一两分钟，所以单独拎出来跑，并打印每个点的耗时。
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from plots import figures_extra as E  # noqa: E402

JOBS = [
    ("fig16  推力包线热力图", E.fig16_envelope),
    ("fig16b 单位推力包线热力图", E.fig16b_specific_thrust),
    ("fig22  节流特性", E.fig22_throttle),
]

if __name__ == "__main__":
    total = time.time()
    for name, fn in JOBS:
        t0 = time.time()
        path = fn()
        print(f"{name:<28s} {time.time() - t0:6.1f}s  -> {os.path.basename(path)}",
              flush=True)
    print(f"合计 {time.time() - total:.1f}s", flush=True)
