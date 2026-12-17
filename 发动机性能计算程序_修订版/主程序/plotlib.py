# -*- coding: utf-8 -*-
"""报告插图绘制库：以厘米为几何单位、以磅为字号，按 DPI 输出位图。

这样图上文字在最终排版宽度（约 15 cm）下的实际磅值可控，打印清晰。
"""
import os, math
from PIL import Image, ImageDraw, ImageFont

DPI = 220
PX = DPI / 2.54          # 每厘米像素数
SS = 2                   # 额外超采样倍数（线条抗锯齿）

F_REG = r'C:\Windows\Fonts\msyh.ttc'
F_BOLD = r'C:\Windows\Fonts\msyhbd.ttc'

C_BLUE = (31, 78, 121)
C_RED = (176, 32, 32)
C_GREEN = (36, 118, 58)
C_ORANGE = (176, 106, 0)
C_PURPLE = (95, 32, 140)
C_TEAL = (0, 100, 92)
C_GRAY = (110, 110, 110)
C_GRID = (214, 219, 226)
C_AXIS = (55, 55, 55)

PT_TICK = 7.6
PT_LABEL = 9.2
PT_TITLE = 10.4
PT_LEG = 7.8

_fcache = {}


def font(pt, bold=False):
    key = (round(pt, 2), bold)
    if key not in _fcache:
        _fcache[key] = ImageFont.truetype(F_BOLD if bold else F_REG, int(round(pt * DPI / 72.0 * SS)))
    return _fcache[key]


def px(cm):
    return cm * PX * SS


def new_canvas(w_cm, h_cm):
    return Image.new('RGB', (int(px(w_cm)), int(px(h_cm))), (255, 255, 255))


def finish(img, path, w_cm, h_cm):
    img = img.resize((int(round(w_cm * PX)), int(round(h_cm * PX))), Image.LANCZOS)
    img.save(path, 'PNG', optimize=True)
    return path


def nice_ticks(lo, hi, n=6):
    """生成落在 [lo, hi] 内、数量 4~8 个的整齐刻度"""
    if hi <= lo:
        hi = lo + 1.0
    span = hi - lo
    mag = 10 ** math.floor(math.log10(span / max(n - 1, 1)))
    best, best_step = None, span / 4
    for k in (20, 10, 5, 2.5, 2, 1, 0.5, 0.25):
        step = k * mag
        start = math.ceil(lo / step - 1e-9) * step
        cnt = int(math.floor((hi - start) / step + 1e-9)) + 1
        if 4 <= cnt <= 8:
            best, best_step = None, step
            ticks = [round(start + i * step, 10) for i in range(cnt)]
            return ticks, step
    # 退化：两端点 + 中点
    step = (hi - lo) / 4.0
    ticks = [round(lo + i * step, 10) for i in range(5)]
    return ticks, step


def fmt_num(v, step):
    if abs(v) < 1e-12:
        return '0'
    if step >= 1:
        return '%d' % round(v)
    d = max(0, int(-math.floor(math.log10(step))))
    return ('%.*f' % (d, v))


class Axis:
    def __init__(self, box, lo, hi, label, n=6):
        self.box = box
        self.lo, self.hi = lo, hi
        self.label = label
        self.ticks, self.step = nice_ticks(lo, hi, n)
        # 不再向外扩展坐标范围，保证刻度与数据映射一致
        if self.hi == self.lo:
            self.hi = self.lo + 1.0

    def y(self, v):
        y0, y1 = self.box[1], self.box[3]
        return y1 - (v - self.lo) / (self.hi - self.lo) * (y1 - y0)


class Plot:
    """box 与坐标均以厘米给出"""

    def __init__(self, w_cm, h_cm, box, xlo, xhi, ylo, yhi, xlabel, ylabel,
                 title='', xstep_n=6, ystep_n=6, base=None, xtick_labels=True):
        self.w, self.h = w_cm, h_cm
        self.img = base if base is not None else new_canvas(w_cm, h_cm)
        self.d = ImageDraw.Draw(self.img)
        self.box = tuple(px(v) for v in box)
        self.xlo, self.xhi = xlo, xhi
        self.xa = Axis(self.box, xlo, xhi, xlabel, xstep_n)
        self.ya = Axis(self.box, ylo, yhi, ylabel, ystep_n)
        self.xa.lo, self.xa.hi = xlo, xhi
        self.title = title
        self.xtick_labels = xtick_labels
        self.y2 = None
        self._legend_items = None
        self._pts = []
        self._tw1 = 0.0
        self._tw2 = 0.0

    # ---- coordinate mapping
    def X(self, v):
        x0, x1 = self.box[0], self.box[2]
        return x0 + (v - self.xa.lo) / (self.xa.hi - self.xa.lo) * (x1 - x0)

    def Y(self, v, y2=False):
        a = self.y2 if y2 else self.ya
        return a.y(v)

    def add_y2(self, ylo, yhi, label, n=6, color=None):
        self.y2 = Axis(self.box, ylo, yhi, label, n)
        self.y2_color = color if color is not None else C_RED
        if self.y2.hi - self.y2.lo < 1e-9:
            self.y2.hi = self.y2.lo + 1.0
        return self.y2

    def axes(self, grid=True):
        d, x0, y0, x1, y1 = self.d, *self.box
        if grid:
            for t in self.ya.ticks:
                yy = self.ya.y(t)
                d.line([(x0, yy), (x1, yy)], fill=C_GRID, width=max(1, int(0.35 * DPI / 72.0 * SS)))
            for t in self.xa.ticks:
                xx = self.X(t)
                d.line([(xx, y0), (xx, y1)], fill=C_GRID, width=max(1, int(0.35 * DPI / 72.0 * SS)))
        lw = max(2, int(0.8 * DPI / 72.0 * SS))
        d.line([(x0, y0), (x0, y1), (x1, y1)], fill=C_AXIS, width=lw)
        if self.y2:
            d.line([(x1, y0), (x1, y1)], fill=getattr(self, 'y2_color', C_RED), width=lw)
        ft = font(PT_TICK)
        tl = 0.10 * PX * SS
        for t in self.xa.ticks:
            xx = self.X(t)
            d.line([(xx, y1), (xx, y1 + tl)], fill=C_AXIS, width=lw)
            if self.xtick_labels:
                s = fmt_num(t, self.xa.step)
                tw = d.textlength(s, font=ft)
                d.text((xx - tw / 2, y1 + tl * 1.6), s, font=ft, fill=C_AXIS)
        for t in self.ya.ticks:
            yy = self.ya.y(t)
            d.line([(x0 - tl, yy), (x0, yy)], fill=C_AXIS, width=lw)
            s = fmt_num(t, self.ya.step)
            tw = d.textlength(s, font=ft)
            d.text((x0 - tl * 1.6 - tw, yy - ft.size * 0.52), s, font=ft, fill=C_AXIS)
            self._tw1 = max(getattr(self, '_tw1', 0.0), tw)
        col2 = getattr(self, 'y2_color', C_RED)
        if self.y2:
            for t in self.y2.ticks:
                yy = self.y2.y(t)
                d.line([(x1, yy), (x1 + tl, yy)], fill=col2, width=lw)
                s = fmt_num(t, self.y2.step)
                tw = d.textlength(s, font=ft)
                d.text((x1 + tl * 1.6, yy - ft.size * 0.52), s, font=ft, fill=col2)
                self._tw2 = max(getattr(self, '_tw2', 0.0), tw)
        fb = font(PT_LABEL)
        if self.xa.label:
            tw = d.textlength(self.xa.label, font=fb)
            d.text(((x0 + x1) / 2 - tw / 2, y1 + 0.30 * PX * SS), self.xa.label, font=fb, fill=C_AXIS)
        if self.ya.label:
            # 纵轴标题固定在版面左侧，与刻度文字保持固定间隙
            self._rot_text(self.ya.label, fb, C_AXIS, 0.25 * PX * SS, (y0 + y1) / 2, 90)
        if self.y2 and self.y2.label:
            self._rot_text(self.y2.label, fb, col2, (self.w - 0.80) * PX * SS,
                           (y0 + y1) / 2, -90)
        if False and self.title:
            ft2 = font(PT_TITLE, True)
            tw = d.textlength(self.title, font=ft2)
            d.text(((x0 + x1) / 2 - tw / 2, 0.06 * PX * SS), self.title, font=ft2, fill=(15, 15, 15))

    def _rot_text(self, s, f, color, cx, cy, angle):
        w = int(self.d.textlength(s, font=f)) + 4
        h = int(f.size * 1.35)
        tmp = Image.new('RGBA', (w, h), (255, 255, 255, 0))
        td = ImageDraw.Draw(tmp)
        td.text((0, 0), s, font=f, fill=color)
        tmp = tmp.rotate(angle, expand=True)
        if angle == 90:
            self.img.paste(tmp, (int(cx), int(cy - tmp.size[1] / 2)), tmp)
        else:
            self.img.paste(tmp, (int(cx), int(cy - tmp.size[1] / 2)), tmp)
        self.d = ImageDraw.Draw(self.img)

    def line(self, xs, ys, color=C_BLUE, marker=None, width=0.9, dash=False, y2=False):
        pts = [(self.X(x), self.Y(y, y2)) for x, y in zip(xs, ys)]
        self._pts.extend(pts)
        w = max(2, int(width * DPI / 72.0 * SS))
        if dash:
            self._dashed(pts, color, w)
        else:
            if len(pts) > 1:
                self.d.line(pts, fill=color, width=w, joint='curve')
        if marker:
            r = 1.5 * DPI / 72.0 * SS
            for (x, y) in pts:
                self._marker(x, y, r, marker, color, w)

    def _dashed(self, pts, color, w, on=None, off=None):
        """沿折线画真虚线（虚线长度以像素计）"""
        on = on if on is not None else 0.10 * PX * SS
        off = off if off is not None else 0.06 * PX * SS
        draw_on = True
        remain = on
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            seg = math.hypot(x2 - x1, y2 - y1)
            t = 0.0
            while t < seg:
                step = min(remain, seg - t)
                if draw_on:
                    xa = x1 + (x2 - x1) * (t / seg)
                    ya = y1 + (y2 - y1) * (t / seg)
                    xb = x1 + (x2 - x1) * ((t + step) / seg)
                    yb = y1 + (y2 - y1) * ((t + step) / seg)
                    self.d.line([(xa, ya), (xb, yb)], fill=color, width=w)
                t += step
                remain -= step
                if remain <= 1e-9:
                    draw_on = not draw_on
                    remain = on if draw_on else off

    def _marker(self, x, y, r, kind, color, w):
        d = self.d
        if kind == 'o':
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255), outline=color, width=w)
        elif kind == 's':
            d.rectangle([x - r, y - r, x + r, y + r], fill=(255, 255, 255), outline=color, width=w)
        elif kind == '^':
            d.polygon([(x, y - r * 1.15), (x - r, y + r * 0.8), (x + r, y + r * 0.8)],
                      fill=(255, 255, 255), outline=color, width=w)
        elif kind == 'D':
            d.polygon([(x, y - r * 1.2), (x + r, y), (x, y + r * 1.2), (x - r, y)],
                      fill=(255, 255, 255), outline=color, width=w)

    def vline(self, xv, color=C_GRAY, width=0.7, dash=True):
        xx = self.X(xv)
        x0, y0, x1, y1 = self.box
        w = max(1, int(width * DPI / 72.0 * SS))
        if dash:
            yy = y0
            while yy < y1:
                self.d.line([(xx, yy), (xx, min(yy + 0.16 * PX * SS, y1))], fill=color, width=w)
                yy += 0.30 * PX * SS
        else:
            self.d.line([(xx, y0), (xx, y1)], fill=color, width=w)

    def annotate(self, x, y, text, color=C_AXIS, size=8.0, dx=0.12, dy=-0.35, y2=False, bold=False):
        px_, py_ = self.X(x), self.Y(y, y2)
        self.d.text((px_ + dx * PX * SS, py_ + dy * PX * SS), text,
                    font=font(size, bold), fill=color)

    def _place_legend(self, bw, bh, loc):
        """自动选择压盖曲线最少的角落"""
        x0, y0, x1, y1 = self.box
        pts = getattr(self, '_pts', [])
        cand = {'ul': (x0 + 0.16 * PX * SS, y0 + 0.14 * PX * SS),
                'ur': (x1 - bw - 0.16 * PX * SS, y0 + 0.14 * PX * SS),
                'll': (x0 + 0.16 * PX * SS, y1 - bh - 0.14 * PX * SS),
                'lr': (x1 - bw - 0.16 * PX * SS, y1 - bh - 0.14 * PX * SS)}
        if loc != 'auto':
            return cand[loc]
        best, best_n = None, None
        for k in ('ur', 'ul', 'lr', 'll'):
            bx, by = cand[k]
            n = sum(1 for (px_, py_) in pts if bx - 0.1 * PX * SS <= px_ <= bx + bw + 0.1 * PX * SS
                    and by - 0.1 * PX * SS <= py_ <= by + bh + 0.1 * PX * SS)
            if best_n is None or n < best_n:
                best, best_n = k, n
        return cand[best]

    def legend(self, items, loc='ur', ncol=1, size=PT_LEG):
        f = font(size)
        pad = 0.10 * PX * SS
        item_h = f.size * 1.55
        colw = max(self.d.textlength(l, font=f) for l, _, _ in items) + 0.95 * PX * SS
        rows = int(math.ceil(len(items) / ncol))
        bw = colw * ncol + pad
        bh = item_h * rows + pad
        bx, by = self._place_legend(bw, bh, loc)
        self.d.rectangle([bx, by, bx + bw, by + bh], fill=(255, 255, 255),
                         outline=(205, 205, 205), width=max(1, int(0.02 * PX * SS)))
        for i, (label, color, marker) in enumerate(items):
            c, r = i % ncol, i // ncol
            lx = bx + pad * 0.6 + c * colw
            ly = by + pad * 0.6 + r * item_h
            ymid = ly + item_h * 0.45
            self.d.line([(lx, ymid), (lx + 0.55 * PX * SS, ymid)], fill=color,
                        width=max(2, int(1.0 * DPI / 72.0 * SS)))
            if marker:
                self._marker(lx + 0.27 * PX * SS, ymid, 1.1 * DPI / 72.0 * SS, marker, color,
                             max(2, int(1.0 * DPI / 72.0 * SS)))
            self.d.text((lx + 0.66 * PX * SS, ly + item_h * 0.08), label, font=f, fill=(25, 25, 25))

    def save(self, path):
        return finish(self.img, path, self.w, self.h)
