"""把课设与 JetForge 两张表并排，输出 markdown 到 out/对比数据.md。"""
import io, os, csv

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")

REF = ("ALT", 11.34, 0.8, 1801.0)


def read_course():
    rows = {}
    with io.open(os.path.join(OUT, "课设对比.csv"), encoding="utf-8") as f:
        for d in csv.DictReader(f):
            key = (d["TAG"], round(float(d["H_km"]), 2), round(float(d["MACH"]), 2),
                   round(float(d["T45"]), 0))
            rows[key] = d
    return rows


def read_jf():
    rows = {}
    with io.open(os.path.join(OUT, "jetforge对比.csv"), encoding="utf-8") as f:
        for line in f:
            p = line.strip().split(",")
            if p[0] not in ("ALT", "MACH", "THR", "SLS"):
                continue
            key = (p[0], round(float(p[1]) / 1000.0, 2), round(float(p[2]), 2), round(float(p[3]), 0))
            rows[key] = dict(N1=float(p[6]), N2=float(p[7]), MDOT=float(p[8]), CORE=float(p[9]),
                             B=float(p[10]), OPR=float(p[11]), T3=float(p[12]), T5=float(p[13]),
                             FN=float(p[14]), SFC=float(p[15]), FAR=float(p[16]))
    return rows


course = read_course()
jf = read_jf()


def num(d, k):
    try:
        return float(d[k])
    except (KeyError, ValueError, TypeError):
        return float("nan")


def f(x, n=2):
    if x != x:
        return "—"
    return ("%." + str(n) + "f") % x


out = []
out.append("### 表 1　同一工况逐项对照（课设 / JetForge）\n")
out.append("| 工况 | 推力 kN 课设/JF | 总流量 kg/s 课设/JF | sfc 课设/JF | OPR 课设/JF | BPR 课设/JF | T3 K 课设/JF | T5 K 课设/JF |")
out.append("|---|---|---|---|---|---|---|---|")

label = {"ALT": "H={0:.2f}km, Ma{1:.2f}", "MACH": "H={0:.2f}km, Ma{1:.2f}", "THR": "T45={3:.0f}K, H={0:.2f}km",
         "SLS": "海平面静止, T45=1801K"}
for key in course:
    a = course[key]
    b = jf.get(key)
    if b is None:
        continue
    tag, H, Ma, T45 = key
    lab = label[tag].format(H, Ma, T45, T45)
    if tag == "ALT":
        lab = "H=%.2f km, Ma%.2f" % (H, Ma)
    elif tag == "MACH":
        lab = "H=%.2f km, Ma%.2f" % (H, Ma)
    out.append("| %s | %s / %s | %s / %s | %s / %s | %s / %s | %s / %s | %s / %s | %s / %s |" % (
        lab, f(num(a, "FN")), f(b["FN"]), f(num(a, "MDOT"), 1), f(b["MDOT"], 1),
        f(num(a, "SFC"), 5), f(b["SFC"], 5), f(num(a, "OPR")), f(b["OPR"]),
        f(num(a, "B")), f(b["B"]), f(num(a, "T3"), 1), f(b["T3"], 1),
        f(num(a, "T5"), 1), f(b["T5"], 1)))

out.append("\n### 表 2　各自归一化到 (11.34 km, Ma0.8, T45=1801)\n")
out.append("| 工况 | F/F₀ 课设 | F/F₀ JF | sfc/sfc₀ 课设 | sfc/sfc₀ JF | ṁ/ṁ₀ 课设 | ṁ/ṁ₀ JF |")
out.append("|---|---|---|---|---|---|---|")
rc = course[REF]
rj = jf[REF]
for key in course:
    a = course[key]
    b = jf.get(key)
    if b is None:
        continue
    fn_c, sf_c, md_c = num(a, "FN"), num(a, "SFC"), num(a, "MDOT")
    if fn_c != fn_c:
        continue
    tag, H, Ma, T45 = key
    lab = "%s %.2f/%.2f" % (tag, H, Ma)
    out.append("| %s | %s | %s | %s | %s | %s | %s |" % (
        lab, f(fn_c / num(rc, "FN"), 3), f(b["FN"] / rj["FN"], 3),
        f(sf_c / num(rc, "SFC"), 3), f(b["SFC"] / rj["SFC"], 3),
        f(md_c / num(rc, "MDOT"), 3), f(b["MDOT"] / rj["MDOT"], 3)))

with io.open(os.path.join(OUT, "对比数据.md"), "w", encoding="utf-8") as fo:
    fo.write("\n".join(out) + "\n")

print("lines:", len(out))
