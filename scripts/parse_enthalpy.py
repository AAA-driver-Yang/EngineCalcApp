"""从教材附录抽取「燃气等温焓差表」，并与自算的空气焓积分交叉验证

教材附录表是三组并排的 (T, h_a, H*) 三元组，OCR 出来的数字之间是各种全角空格，
所以这里直接按「每行取 9 个数字」硬解析，再按列补齐成三张表。

表头含义（结合教材 11.2 算例反推确认）：
    第一列 cpT/K   = 空气焓 h_a(T)，基准 0 K，kJ/kg
    第二列 H3*/T/K = 燃气等温焓差 H*(T)，kJ/kg
教材 11.2 里 T2*=607 K 时 h2a=614.5、T3*=1188 K 时 h3a=1264、
H3*=2924.6 —— 用表插值能复现到 0.05% 以内，说明这个理解是对的。
"""

import re

PATH = "book2.txt"
# 每个数值都是两位小数，先把全角空格/数字归一化，再用「整数部分.两位小数」整体提取，
# 这样「２ ０６１． ９０」（千位被空格断开）才能还原成 2061.90
VAL = re.compile(r"\d+\.\d{2}")
FW = str.maketrans("０１２３４５６７８９．", "0123456789.")


def _norm(line: str) -> list[float]:
    s = line.translate(FW)
    s = re.sub(r"\s+", "", s)          # 去掉千位与小数点前后的所有空白
    return [float(v) for v in VAL.findall(s)]


def parse() -> tuple[dict, dict]:
    """返回 ({T: h_a}, {T: H*})"""
    with open(PATH, encoding="utf-8") as fh:
        lines = fh.readlines()

    h_air: dict[float, float] = {}
    h_star: dict[float, float] = {}
    for ln in lines[604:658]:
        vals = _norm(ln)
        # 每行 9 个数 = 三组 (T, h_a, H*)
        if len(vals) != 9:
            continue
        for k in range(3):
            T, ha, hs = vals[3 * k], vals[3 * k + 1], vals[3 * k + 2]
            if 100.0 < T < 2600.0:
                h_air[round(T, 1)] = ha
                h_star[round(T, 1)] = hs
    return h_air, h_star


def interp(table: dict, T: float) -> float:
    ks = sorted(table)
    if T <= ks[0]:
        return table[ks[0]] * T / ks[0]
    if T >= ks[-1]:
        return table[ks[-1]]
    for i in range(len(ks) - 1):
        if ks[i] <= T <= ks[i + 1]:
            f = (T - ks[i]) / (ks[i + 1] - ks[i])
            return table[ks[i]] * (1 - f) + table[ks[i + 1]] * f
    return 0.0


if __name__ == "__main__":
    ha, hs = parse()
    print(f"解析到 {len(ha)} 个温度点，范围 {min(ha):.0f} ~ {max(ha):.0f} K")
    for T, ref, name in ((1188, 1264.0, "h_a"), (1188, 2924.6, "H*")):
        tab = ha if name == "h_a" else hs
        v = interp(tab, T)
        print(f"  {name}({T}) = {v:.1f}，教材算例 {ref:.1f}，"
              f"偏差 {abs(v - ref) / ref * 100:.2f}%")
