"""通读报告查反噬：前面几轮改了大气常数、油气比口径、图号，旧章节可能没跟上

做法：把 docx 全部段落和表格单元格拉成一行行文本，找几个「同一事实在多处出现」
的关键数字，看它们是不是处处一致。不一致的就是改动漏网的地方。

检查项：
    设计点推力 137.07 kN / 136.96 / 137.1
    设计点耗油率 0.0711 / 0.0697
    设计点来流压力 21 514 / 21 449
    涵道比 6.68 / 6.7
    总增压比 41.99 / 42
    教材算例推力 36 495
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from docx import Document  # noqa: E402

DOCX = "report/课程设计报告.docx"

# 每项：名字 → (正则, 期望说明)
WATCH = {
    "设计点推力": r"13[0-9]\.\d{1,2}\s*kN",
    "设计点 sfc": r"0\.0(6[0-9]|7[0-9])\d{0,3}",
    "来流压力": r"21\s?[45]\d\d\s?\.?\d*\s?Pa|21\s?[45]\d\d",
    "涵道比": r"6\.6\d",
    "总增压比": r"4[12]\.\d{0,2}",
}


def lines_of(doc):
    out = []
    for i, p in enumerate(doc.paragraphs):
        t = p.text.strip()
        if t:
            out.append((f"P{i}", t))
    for ti, tb in enumerate(doc.tables):
        for ri, row in enumerate(tb.rows):
            cells = [c.text.strip() for c in row.cells]
            txt = " | ".join(cells)
            if txt.strip(" |"):
                out.append((f"T{ti}R{ri}", txt))
    return out


def main():
    doc = Document(DOCX)
    lines = lines_of(doc)

    print(f"全文 {len(doc.paragraphs)} 段、{len(doc.tables)} 表，抽出 {len(lines)} 行文本\n")

    # 1) 同一数值出现几次，是否自洽
    print("关键数值出现处：")
    for name, pat in WATCH.items():
        hits = [(tag, t) for tag, t in lines if re.search(pat, t)]
        print(f"\n  【{name}】命中 {len(hits)} 处")
        for tag, t in hits[:6]:
            snippet = re.search(pat, t)
            print(f"    {tag:>8s}  …{t[max(0, snippet.start() - 18):snippet.end() + 18]}…")

    # 2) 交叉引用是否指向存在的章节
    print("\n章节交叉引用：")
    heads = [t for tag, t in lines if re.match(r"^\d+(\.\d+)?\s", t) and tag.startswith("P")]
    body = " ".join(t for tag, t in lines)
    refs = set(re.findall(r"第?\s*(\d+\.\d+)\s*节", body))
    for r in sorted(refs):
        ok = any(h.startswith(r + " ") or h.startswith(r + "  ") for h in heads)
        print(f"    引用 {r} 节 -> {'存在' if ok else '**标题未找到，可能是漏网**'}")

    # 3) 图号、表号连续性
    print("\n图表编号：")
    for kind, pat in (("图", r"图\s*(\d+-\d+)"), ("表", r"表\s*(\d+-\d+)")):
        ids = sorted(set(re.findall(pat, body)))
        print(f"    {kind}: {', '.join(ids)}")


if __name__ == "__main__":
    main()
