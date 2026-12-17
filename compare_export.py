"""把课设软件在 (H, Ma, T45) 上的点导成 CSV，供与 JetForge 对表。

输出：out/课设对比.csv（UTF-8）
注意：offdesign.solve 的 H 单位是 km，不是 m。
"""
import os, sys, io

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine import config as cfgmod
from engine import offdesign, turbofan

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(OUT, exist_ok=True)

d = turbofan.design_point(cfgmod.load(None) or None)
c = d["输入"]

rows = []


def emit(tag, H_km, Ma, t45):
    try:
        r = offdesign.solve(d, H_km, Ma, t45)
    except Exception as e:
        rows.append("%s,%.4f,%.4f,%.1f,nan,nan,nan,nan,nan,nan,nan,nan,nan,nan,nan,ERR:%s"
                    % (tag, H_km, Ma, t45, type(e).__name__))
        return
    st, pf, so, qm = r["站位"], r["性能"], r["解"], r["流量"]
    rows.append("%s,%.4f,%.4f,%.1f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.2f,%.2f,%.4f,%.6f,%.5f" % (
        tag, H_km, Ma, t45,
        so["N̄_LP"], so["N̄_HP"],
        qm["qm_core"] + qm["qm_bp"], qm["qm_core"], so["B"],
        pf["总增压比"], st["4"]["T*"], st["5"]["T*"],
        pf["F"] / 1000.0, pf["sfc"], pf["f"]))


for h in (0.0, 3.0, 6.0, 9.0, 11.34, 12.0):
    emit("ALT", h, 0.80, 1801.0)
for m in (0.0, 0.2, 0.4, 0.6, 0.8, 0.85, 0.9):
    emit("MACH", 11.34, m, 1801.0)
for t in (1300.0, 1400.0, 1500.0, 1600.0, 1700.0, 1801.0):
    emit("THR", 11.34, 0.80, t)
emit("SLS", 0.0, 0.0, 1801.0)

head = "TAG,H_km,MACH,T45,N_LP,N_HP,MDOT,CORE,B,OPR,T3,T5,FN,SFC,FAR"
with io.open(os.path.join(OUT, "课设对比.csv"), "w", encoding="utf-8", newline="") as f:
    f.write(head + "\n" + "\n".join(rows) + "\n")

print("rows:", len(rows))
