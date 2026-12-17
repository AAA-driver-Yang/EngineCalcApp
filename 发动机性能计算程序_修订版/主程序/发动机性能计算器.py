# -*- coding: utf-8 -*-
"""
发动机热力计算器（桌面软件）
分别排气涡扇 / 涡喷设计点热力计算、特性与参数影响分析

运行：python 发动机性能计算器.py
"""
import os
import sys
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageTk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
import charts_gui

APP_TITLE = '发动机热力计算器  —  分别排气涡扇 / 涡喷'
FONT = ('Microsoft YaHei UI', 9)
FONT_B = ('Microsoft YaHei UI', 9, 'bold')
FONT_T = ('Microsoft YaHei UI', 13, 'bold')

BG = '#f2f5f9'
CARD = '#ffffff'


class App(tk.Tk):
    # ---------------------------------------------------------------- 初始化
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry('1240x840')
        self.minsize(1120, 740)
        self.configure(bg=BG)
        self.vars = {}
        self.res = None
        self._photo = None
        self._chart_key = tk.StringVar(value=charts_gui.CHARTS[0][0])
        self._after_id = None
        self._last_chart = None
        self._stale = False          # 结果是否已过期
        self._stale_why = ''

        self._style()
        self._build()
        self.load_params(core.default_params())
        self.calculate()
        self.after_idle(self.show_chart)

    def load_params(self, p):
        keys = ('B', 'T4', 'H', 'Ma', 'pi_fan', 'pi_lpc', 'pi_hpc',
                'eta_fan', 'eta_lpc', 'eta_hpc', 'eta_hpt', 'eta_lpt', 'eta_b',
                'sig_i', 'sig_b', 'sig_byp', 'sig_e', 'sig_e2',
                'eta_hpm', 'eta_lpm', 'eta_mp', 'ct0', 'd1', 'd2', 'beta')
        for k in keys:
            if k in self.vars:
                self.vars[k].set(str(p[k]))
        self.vars['qm'].set(str(p['qm']))
        self.vars['pi_total'].set('%.2f' % (p['pi_fan'] * p['pi_lpc'] * p['pi_hpc']))

    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use('clam')
        except tk.TclError:
            pass
        st.configure('.', font=FONT, background=BG)
        st.configure('TFrame', background=BG)
        st.configure('Card.TFrame', background=CARD)
        st.configure('TLabel', background=BG, font=FONT)
        st.configure('Card.TLabel', background=CARD, font=FONT)
        st.configure('Title.TLabel', background=BG, font=FONT_T, foreground='#1f4e79')
        st.configure('Hint.TLabel', background=BG, font=('Microsoft YaHei UI', 8),
                     foreground='#6b7280')
        st.configure('TLabelframe', background=BG, borderwidth=1, relief='solid')
        st.configure('TLabelframe.Label', background=BG, font=FONT_B, foreground='#1f4e79')
        st.configure('TButton', font=FONT, padding=(8, 4))
        st.configure('Go.TButton', font=('Microsoft YaHei UI', 10, 'bold'), padding=(10, 6))
        st.configure('TNotebook', background=BG)
        st.configure('TNotebook.Tab', font=FONT, padding=(14, 6))
        st.configure('Treeview', font=FONT, rowheight=24, background=CARD,
                     fieldbackground=CARD)
        st.configure('Treeview.Heading', font=FONT_B)
        st.map('Treeview', background=[('selected', '#cfe3f7')])
        st.configure('TEntry', padding=2)
        st.configure('TCombobox', padding=2)

    # ---------------------------------------------------------------- 界面
    def _build(self):
        root = ttk.Frame(self)
        root.pack(fill='both', expand=True, padx=10, pady=(8, 4))
        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)

        left = ttk.Frame(root, width=418)
        left.grid(row=0, column=0, sticky='nsw', padx=(0, 10))
        left.grid_propagate(False)
        self._build_params(left)

        right = ttk.Frame(root)
        right.grid(row=0, column=1, sticky='nsew')
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        self._build_tabs(right)

        self.status = tk.StringVar(value='就绪')
        bar = ttk.Frame(self)
        bar.pack(fill='x', padx=12, pady=(0, 6))
        ttk.Label(bar, textvariable=self.status, style='Hint.TLabel').pack(side='left')
        ttk.Label(bar, text='计算方法：定比热容法（教材第 11 章）', style='Hint.TLabel').pack(side='right')

    def _field(self, parent, row, col, text, key, width=8, readonly=False):
        ttk.Label(parent, text=text, style='Card.TLabel').grid(
            row=row, column=col * 2, sticky='e', padx=(4, 4), pady=1)
        var = tk.StringVar()
        self.vars[key] = var
        e = ttk.Entry(parent, textvariable=var, width=width,
                      state='readonly' if readonly else 'normal')
        e.grid(row=row, column=col * 2 + 1, sticky='w', pady=1, padx=(0, 6))
        if not readonly:
            e.bind('<Return>', lambda _e: self.calculate())
            e.bind('<FocusOut>', lambda _e: self.calculate())
            var.trace_add('write', lambda *_a: self._mark_stale('参数已修改'))
        return e

    def _mark_stale(self, why=''):
        """输入变化后把已有结果标记为过期，并禁用导出"""
        if self.res is None:
            return
        if not self._stale:
            self._stale = True
            self._stale_why = why
            self.status.set('结果已过期（%s），请重新计算后再导出' % why)

    def _build_params(self, parent):
        # 学号
        g0 = ttk.LabelFrame(parent, text=' 学号 ', padding=(6, 4))
        g0.pack(fill='x', pady=(0, 5))
        box = ttk.Frame(g0, style='Card.TFrame')
        box.pack(fill='x')
        ttk.Label(box, text='后两位 n', style='Card.TLabel').pack(side='left', padx=(2, 6))
        self.vars['n'] = tk.StringVar(value='66')
        e = ttk.Entry(box, textvariable=self.vars['n'], width=6)
        e.pack(side='left')
        e.bind('<Return>', lambda _e: self.apply_id())
        ttk.Button(box, text='按学号填充', command=self.apply_id).pack(side='left', padx=8)
        ttk.Label(g0, text='B = 4 + 0.04n，T4* = 1600 + 3n，H = 10 + 0.02n',
                  style='Card.TLabel', foreground='#6b7280',
                  wraplength=262).pack(anchor='w', padx=2, pady=(3, 0))

        # 设计条件（单列）
        g1 = ttk.LabelFrame(parent, text=' 设计条件 ', padding=(6, 4))
        g1.pack(fill='x', pady=(0, 5))
        self._field(g1, 0, 0, '涵道比 B', 'B')
        self._field(g1, 1, 0, '涡轮前温度 T4* (K)', 'T4')
        self._field(g1, 2, 0, '飞行高度 H (km)', 'H')
        self._field(g1, 3, 0, '飞行马赫数 Ma0', 'Ma')

        # 循环参数（单列）
        g2 = ttk.LabelFrame(parent, text=' 循环参数 ', padding=(6, 4))
        g2.pack(fill='x', pady=(0, 5))
        self._field(g2, 0, 0, '风扇增压比 π_fan', 'pi_fan')
        self._field(g2, 1, 0, '增压级增压比 π_LPC', 'pi_lpc')
        self._field(g2, 2, 0, '高压压气机增压比 π_HPC', 'pi_hpc')
        self._field(g2, 3, 0, '总增压比 πΣ', 'pi_total', readonly=True)
        self._field(g2, 4, 0, '空气流量 qm (kg/s)', 'qm')

        # 效率（双列，短标签）
        g3 = ttk.LabelFrame(parent, text=' 部件效率 ', padding=(6, 4))
        g3.pack(fill='x', pady=(0, 5))
        self._field(g3, 0, 0, '风扇', 'eta_fan', width=6)
        self._field(g3, 0, 1, '增压级', 'eta_lpc', width=6)
        self._field(g3, 1, 0, '高压压气机', 'eta_hpc', width=6)
        self._field(g3, 1, 1, '高压涡轮', 'eta_hpt', width=6)
        self._field(g3, 2, 0, '低压涡轮', 'eta_lpt', width=6)
        self._field(g3, 2, 1, '燃烧效率', 'eta_b', width=6)

        # 损失与引气（双列）
        g4 = ttk.LabelFrame(parent, text=' 损失系数与引气 ', padding=(6, 4))
        g4.pack(fill='x', pady=(0, 5))
        self._field(g4, 0, 0, '进气道 σi', 'sig_i', width=6)
        self._field(g4, 0, 1, '燃烧室 σb', 'sig_b', width=6)
        self._field(g4, 1, 0, '外涵道 σm', 'sig_byp', width=6)
        self._field(g4, 1, 1, '内涵喷管 σe', 'sig_e', width=6)
        self._field(g4, 2, 0, '外涵喷管 σe2', 'sig_e2', width=6)
        self._field(g4, 2, 1, '高压轴 ηm', 'eta_hpm', width=6)
        self._field(g4, 3, 0, '低压轴 ηm', 'eta_lpm', width=6)
        self._field(g4, 3, 1, '功率提取 ηmp', 'eta_mp', width=6)
        self._field(g4, 4, 0, '冷却气 δ1', 'd1', width=6)
        self._field(g4, 4, 1, '冷却气 δ2', 'd2', width=6)
        self._field(g4, 5, 0, '飞机引气 β', 'beta', width=6)

        self._field(g4, 5, 1, '提取功 kJ/kg', 'ct0', width=6)

        # 按钮
        bt = ttk.Frame(parent)
        bt.pack(fill='x', pady=(2, 0))
        ttk.Button(bt, text='开始计算', style='Go.TButton',
                   command=self.calculate).pack(side='left', fill='x', expand=True, padx=(0, 4))
        ttk.Button(bt, text='恢复默认', command=self.reset).pack(side='left', padx=(0, 4))
        ttk.Button(bt, text='导出 Excel', command=self.export_excel).pack(side='left')

    def _build_tabs(self, parent):
        # 关键结果横幅
        strip = ttk.Frame(parent, style='Card.TFrame', padding=(12, 8))
        strip.grid(row=0, column=0, sticky='ew', pady=(0, 6))
        self.cards = {}
        for i, (key, title, unit) in enumerate((
                ('F', '总推力', 'kN'), ('Fs', '单位推力', 'N/(kg/s)'),
                ('sfc', '单位耗油率', 'kg/(N·h)'), ('qm', '空气流量', 'kg/s'),
                ('fuel', '燃油流量', 'kg/s'))):
            cell = ttk.Frame(strip, style='Card.TFrame')
            cell.grid(row=0, column=i, sticky='w', padx=(0, 20))
            ttk.Label(cell, text='%s / %s' % (title, unit), style='Card.TLabel',
                      foreground='#6b7280').grid(row=0, column=0, sticky='w')
            v = ttk.Label(cell, text='—', style='Card.TLabel',
                          font=('Microsoft YaHei UI', 15, 'bold'), foreground='#1f4e79')
            v.grid(row=1, column=0, sticky='w')
            self.cards[key] = v

        nb = ttk.Notebook(parent)
        nb.grid(row=1, column=0, sticky='nsew')
        self.nb = nb

        # --- 截面参数
        f1 = ttk.Frame(nb, padding=6)
        nb.add(f1, text='  各截面参数  ')
        f1.rowconfigure(1, weight=1)
        f1.columnconfigure(0, weight=1)
        self.lbl_design = ttk.Label(f1, text='', font=FONT_B, foreground='#1f4e79')
        self.lbl_design.grid(row=0, column=0, sticky='w', pady=(0, 4))

        cols = ('a', 'b', 'c', 'd', 'e', 'f', 'g', 'h')
        heads = ('截面', '名称', '总温 T*/K', '总压 p*/kPa', '静温 T/K', '静压 p/kPa',
                 '相对流量', '备注')
        widths = (46, 112, 76, 86, 72, 80, 64, 138)
        self.tv1 = ttk.Treeview(f1, columns=cols, show='headings', height=12)
        for c, h, w in zip(cols, heads, widths):
            self.tv1.heading(c, text=h)
            self.tv1.column(c, width=w, anchor='w' if c in ('b', 'h') else 'center')
        self.tv1.grid(row=1, column=0, sticky='nsew')
        sb = ttk.Scrollbar(f1, orient='vertical', command=self.tv1.yview)
        sb.grid(row=1, column=1, sticky='ns')
        self.tv1.configure(yscrollcommand=sb.set)
        self.tv1.tag_configure('odd', background='#f7f9fc')
        self.tv1.tag_configure('key', background='#eaf3fb')

        # --- 性能汇总
        f2 = ttk.Frame(nb, padding=6)
        nb.add(f2, text='  性能汇总  ')
        f2.rowconfigure(1, weight=1)
        f2.columnconfigure(0, weight=1)
        self.lbl_perf = ttk.Label(f2, text='', font=FONT_B, foreground='#1f4e79')
        self.lbl_perf.grid(row=0, column=0, sticky='w', pady=(0, 4))
        cols2 = ('a', 'b', 'c')
        self.tv2 = ttk.Treeview(f2, columns=cols2, show='headings', height=15)
        for c, h, w in zip(cols2, ('项目', '数值', '单位'), (240, 130, 140)):
            self.tv2.heading(c, text=h)
            self.tv2.column(c, width=w, anchor='w' if c == 'a' else 'center')
        self.tv2.grid(row=1, column=0, sticky='nsew')
        sb2 = ttk.Scrollbar(f2, orient='vertical', command=self.tv2.yview)
        sb2.grid(row=1, column=1, sticky='ns')
        self.tv2.configure(yscrollcommand=sb2.set)
        self.tv2.tag_configure('odd', background='#f7f9fc')
        self.tv2.tag_configure('best', background='#eaf7ee')

        # --- 曲线
        f3 = ttk.Frame(nb, padding=6)
        nb.add(f3, text='  特性曲线  ')
        f3.rowconfigure(1, weight=1)
        f3.columnconfigure(0, weight=1)
        top = ttk.Frame(f3)
        top.grid(row=0, column=0, sticky='ew', pady=(0, 4))
        ttk.Label(top, text='图表选择：').pack(side='left')
        cb = ttk.Combobox(top, textvariable=self._chart_key, state='readonly',
                          values=[c[0] for c in charts_gui.CHARTS], width=16, font=FONT)
        cb.pack(side='left')
        cb.bind('<<ComboboxSelected>>', lambda _e: self.show_chart())
        ttk.Button(top, text='保存此图', command=self.save_chart).pack(side='right')
        self.canvas_holder = ttk.Frame(f3, style='Card.TFrame')
        self.canvas_holder.grid(row=1, column=0, sticky='nsew')
        self.chart_lbl = ttk.Label(self.canvas_holder, style='Card.TLabel', anchor='center')
        self.chart_lbl.pack(fill='both', expand=True)
        self.canvas_holder.bind('<Configure>', self._on_resize)

    # ---------------------------------------------------------------- 参数
    def apply_id(self):
        try:
            n = int(self.vars['n'].get())
            if not 0 <= n <= 99:
                raise ValueError
        except Exception:
            messagebox.showwarning('提示', '请输入 0~99 的学号后两位')
            return
        d = core.from_student_id(n)
        for k in ('B', 'T4', 'H'):
            self.vars[k].set(self._fmt(d[k]))
        self.calculate()

    @staticmethod
    def _fmt(v):
        if isinstance(v, float):
            if abs(v) >= 100:
                return '%.0f' % v
            if abs(v) >= 1:
                return '%.2f' % v
            return '%.3f' % v
        return str(v)

    def read_params(self):
        """读取界面参数：先逐字段解析（格式错误），再交给 core 统一校验（范围错误）"""
        p = core.default_params()
        p['n'] = 66
        keys = ['B', 'T4', 'H', 'Ma', 'pi_fan', 'pi_lpc', 'pi_hpc', 'qm',
                'eta_fan', 'eta_lpc', 'eta_hpc', 'eta_hpt', 'eta_lpt', 'eta_b',
                'sig_i', 'sig_b', 'sig_byp', 'sig_e', 'sig_e2',
                'eta_hpm', 'eta_lpm', 'eta_mp', 'ct0', 'd1', 'd2', 'beta']
        bad = []
        for k in keys:
            txt = self.vars[k].get().strip()
            if txt == '':
                bad.append('%s 为空' % core.FIELD_CN.get(k, k))
                continue
            try:
                v = float(txt)
            except ValueError:
                bad.append('%s“%s”不是有效数字' % (core.FIELD_CN.get(k, k), txt))
                continue
            if v != v or v in (float('inf'), float('-inf')):
                bad.append('%s 不是有效数值' % core.FIELD_CN.get(k, k))
                continue
            p[k] = v
        nt = self.vars['n'].get().strip()
        try:
            p['n'] = int(nt)
        except ValueError:
            bad.append('学号后两位“%s”不是有效数字' % nt)
        if bad:
            raise ValueError('；'.join(bad))
        errs = core.validate_params(p)
        if errs:
            raise ValueError('；'.join('%s %s' % (core.FIELD_CN.get(k, k), m)
                                      for k, m in errs))
        return p

    def reset(self):
        self.vars['n'].set('66')
        self.load_params(core.default_params())
        self.calculate()

    # ---------------------------------------------------------------- 计算
    def calculate(self):
        try:
            p = self.read_params()
        except ValueError as e:
            self.status.set('参数错误：%s' % e)
            messagebox.showwarning('参数错误', str(e))
            return
        t0 = time.time()
        try:
            self.res = core.build_all(p)
        except ValueError as e:
            self.status.set('参数错误：%s' % e)
            messagebox.showwarning('参数错误', str(e))
            return
        except Exception as e:
            self.status.set('无法计算：%s。请检查涵道比、增压比与涡轮前温度是否匹配。' % e)
            return
        self._stale = False
        self._stale_why = ''
        self.vars['pi_total'].set('%.2f' % self.res['design']['pi_total'])
        dd = self.res['design']
        self.cards['F'].config(text='%.2f' % (dd['F_total'] / 1000))
        self.cards['Fs'].config(text='%.1f' % dd['Fs'])
        self.cards['sfc'].config(text='%.4f' % dd['sfc'])
        self.cards['qm'].config(text='%.1f' % dd['qm'])
        self.cards['fuel'].config(text='%.3f' % dd['fuel'])
        self._fill_stations()
        self._fill_perf()
        records = self.res['speed'] + self.res['alt']
        fallback = sum(x['ok'] and x['r']['mode'] in ('area_only', 'approx') for x in records)
        failed = sum(not x['ok'] for x in records)
        msg = ('计算完成（%.0f ms）   Fs = %.2f   sfc = %.4f'
               % ((time.time() - t0) * 1000, dd['Fs'], dd['sfc']))
        if fallback or failed:
            msg += f'   速度和高度特性中 {fallback} 点切换模型，{failed} 点不可行'
        if self.res.get('turbojet') is None:
            msg += '   涡喷对照失败：%s' % self.res.get('turbojet_err', '')
        self.status.set(msg)
        self.show_chart()

    def _fill_stations(self):
        d = self.res['design']
        tv = self.tv1
        tv.delete(*tv.get_children())
        dash = '—'
        rows = [
            ('0', '远前方', d['T0t'], d['p0t'], d['T0'], d['p0'], 1 + d['B'], ''),
            ('1', '进气道出口', d['T1'], d['p1'], None, None, 1 + d['B'], ''),
            ('2', '风扇出口（内涵）', d['T22'], d['p22'], None, None, 1.0, ''),
            ('13', '风扇出口（外涵）', d['T13'], d['p13'], None, None, d['B'], ''),
            ('21', '增压级出口', d['T21'], d['p21'], None, None, 1.0, ''),
            ('3', '高压压气机出口', d['T3'], d['p3'], None, None, 1.0, ''),
            ('4', '燃烧室出口', d['T4'], d['p4'], None, None, d['w4'], 'f = %.4f' % d['f']),
            ('4.5', '高压涡轮出口', d['T45'], d['p45'], None, None, d['w4a'],
             'πHPT = %.3f' % d['pi_hpt']),
            ('5', '低压涡轮出口', d['T5'], d['p5'], None, None, d['w4c'],
             'πLPT = %.3f' % d['pi_lpt']),
            ('9', '内涵喷管出口', d['T9t'], d['p9t'], d['T9'], d['p9'], d['w4c'],
             'M9 = %.2f，A9 = %.4f m²' % (d['M9'], d['A9abs'])),
        ]
        if d['bypass_ok']:
            rows.append(('19', '外涵喷管出口', d['T19t'], d['p19t'], d['T19'], d['p19'],
                         d['B'], 'M19 = %.2f，A19 = %.4f m²' % (d['M19'], d['A19abs'])))
        else:
            rows.append(('19', '外涵喷管出口', None, None, None, None, 0.0,
                         'B = 0，无外涵'))
        mc = d['m_core']
        for i, (tag, name, Tt, pt, Ts, ps, w, note) in enumerate(rows):
            tags = ['key'] if tag in ('4', '9', '19') else (['odd'] if i % 2 else [])
            def ft(v):
                return dash if v is None else '%.2f' % v
            def fp(v):
                return dash if v is None else '%.1f' % (v / 1000)
            tv.insert('', 'end', values=(tag, name, ft(Tt), fp(pt), ft(Ts), fp(ps),
                                         '%.4f' % w, note), tags=tags)
        self.lbl_design.config(
            text='设计点：B = %.2f，T4* = %.0f K，H = %.2f km，Ma0 = %.2f，πΣ = %.2f'
                 % (d['B'], d['T4'], d['H'], d['Ma'], d['pi_total']))

    def _fill_perf(self):
        d = self.res['design']
        j = self.res['turbojet']
        dash = '—'

        def g(v, f='%.4f'):
            return dash if v is None else (f % v)

        tv = self.tv2
        tv.delete(*tv.get_children())
        rows = [
            ('总推力 F', '%.2f' % (d['F_total'] / 1000), 'kN', 'key'),
            ('单位推力 Fs', '%.2f' % d['Fs'], 'N/(kg/s)', 'key'),
            ('单位耗油率 sfc', '%.4f' % d['sfc'], 'kg/(N·h)', 'key'),
            ('燃油流量 qmf', '%.3f' % d['fuel'], 'kg/s', 'key'),
            ('—— 流量与尺寸 ——', '', '', 'odd'),
            ('总空气流量 qm', '%.2f' % d['qm'], 'kg/s', ''),
            ('内涵流量', '%.2f' % d['m_core'], 'kg/s', ''),
            ('外涵流量', '%.2f' % (d['m_all'] - d['m_core']), 'kg/s', ''),
            ('内涵喷管出口面积 A9', '%.4f' % d['A9abs'], 'm²', ''),
            ('外涵喷管出口面积 A19', g(d['A19abs'] if d['bypass_ok'] else None), 'm²', ''),
            ('内涵净推力', '%.3f' % (d['core_net'] / 1000), 'kN', ''),
            ('外涵净推力', '%.3f' % (d['bypass_net'] / 1000), 'kN', ''),
            ('内涵净推力占比', '%.1f' % (d['core_share'] * 100), '%', ''),
            ('内涵喷管出口速度 V9', '%.2f' % d['V9'], 'm/s', ''),
            ('外涵喷管出口速度 V19', g(d['V19'], '%.2f'), 'm/s', ''),
            ('内涵喷管落压比', '%.3f' % d['npr9'], '—', ''),
            ('外涵喷管落压比', g(d['npr19'], '%.3f'), '—', ''),
            ('油气比 f', '%.4f' % d['f'], '—', ''),
            ('总增压比 πΣ', '%.2f' % d['pi_total'], '—', ''),
            ('高压涡轮落压比', '%.3f' % d['pi_hpt'], '—', ''),
            ('低压涡轮落压比', '%.3f' % d['pi_lpt'], '—', ''),
        ]
        if j is None:
            rows.append(('—— 涡喷方案（B = 0）——', '', '', 'odd'))
            rows.append(('涡喷对照未完成', self.res.get('turbojet_err', '')[:40], '', ''))
        else:
            rows += [
                ('—— 涡喷方案（B = 0，同部件参数）——', '', '', 'odd'),
                ('涡喷单位推力 Fs', '%.2f' % j['Fs'], 'N/(kg/s)', ''),
                ('涡喷单位耗油率 sfc', '%.4f' % j['sfc'], 'kg/(N·h)', ''),
                ('涡喷总推力（同流量）', '%.2f' % (j['Fs'] * d['qm'] / 1000), 'kN', ''),
                ('相对涡喷：Fs', '%+.1f' % ((d['Fs'] / j['Fs'] - 1) * 100), '%', 'best'),
                ('相对涡喷：sfc', '%+.1f' % ((d['sfc'] / j['sfc'] - 1) * 100), '%', 'best'),
            ]
        for i, (a, b, c, tag) in enumerate(rows):
            tags = [tag] if tag else (['odd'] if i % 2 else [])
            tv.insert('', 'end', values=(a, b, c), tags=tags)
        self.lbl_perf.config(text='设计点性能（总空气流量 %.2f kg/s，总推力 %.2f kN）'
                             % (d['qm'], d['F_total'] / 1000))

    # ---------------------------------------------------------------- 曲线
    def _on_resize(self, _e=None):
        if self._after_id:
            self.after_cancel(self._after_id)
        self._after_id = self.after(240, self.show_chart)

    def show_chart(self):
        if not self.res:
            return
        name = self._chart_key.get()
        fn = dict(charts_gui.CHARTS).get(name)
        if not fn:
            return
        try:
            img = fn(self.res)
        except Exception as e:
            self._last_chart = None
            self.chart_lbl.configure(image='')
            self.status.set('绘图失败：%s' % e)
            return
        self._last_chart = img
        w = max(self.canvas_holder.winfo_width() - 8, 480)
        h = max(self.canvas_holder.winfo_height() - 8, 300)
        iw, ih = img.size
        k = min(w / iw, h / ih)
        disp = img.resize((max(int(iw * k), 1), max(int(ih * k), 1)), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(disp)
        self.chart_lbl.configure(image=self._photo)

    def save_chart(self):
        if self._last_chart is None:
            return
        if self._stale:
            messagebox.showwarning('结果已过期', '参数已修改但尚未重新计算，图片是旧结果。\n请先点“开始计算”。')
            return
        name = self._chart_key.get()
        path = filedialog.asksaveasfilename(
            title='保存图片', defaultextension='.png',
            initialfile='%s.png' % name,
            filetypes=[('PNG 图片', '*.png')])
        if path:
            self._last_chart.save(path, 'PNG')
            self.status.set('图片已保存：%s' % path)

    # ---------------------------------------------------------------- 导出
    def export_excel(self):
        if not self.res:
            return
        if self._stale:
            messagebox.showwarning('结果已过期', '参数已修改但尚未重新计算，导出的是旧结果。\n请先点“开始计算”。')
            return
        path = filedialog.asksaveasfilename(
            title='导出计算结果', defaultextension='.xlsx',
            initialfile='发动机性能计算结果.xlsx',
            filetypes=[('Excel 工作簿', '*.xlsx')])
        if not path:
            return
        try:
            self._write_excel(path)
        except Exception as e:
            messagebox.showerror('导出失败', str(e))
            return
        self.status.set('已导出：%s' % path)
        if messagebox.askyesno('导出完成', '已导出到：\n%s\n\n是否打开？' % path):
            os.startfile(path)

    def _write_excel(self, path):
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
        from openpyxl.drawing.image import Image as XLImage
        from openpyxl.utils import get_column_letter

        d = self.res['design']
        j = self.res['turbojet']
        dash = '—'
        wb = Workbook()
        thin = Side(style='thin', color='B8C2CC')
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        head_fill = PatternFill('solid', fgColor='DCE6F1')
        head_font = Font(name='微软雅黑', size=10, bold=True)
        body_font = Font(name='微软雅黑', size=10)
        warn_font = Font(name='微软雅黑', size=10, color='C00000')

        def table(ws, title, headers, rows, widths=None, start=1, note=None):
            ws.cell(row=start, column=1, value=title).font = Font(
                name='微软雅黑', size=12, bold=True)
            if note:
                c = ws.cell(row=start + 1, column=1, value=note)
                c.font = Font(name='微软雅黑', size=9, italic=True, color='808080')
                start += 1
            r0 = start + 1
            for jj, h in enumerate(headers, 1):
                c = ws.cell(row=r0, column=jj, value=h)
                c.font, c.fill, c.border = head_font, head_fill, border
                c.alignment = Alignment(horizontal='center', vertical='center',
                                        wrap_text=True)
            for ii, row in enumerate(rows, 1):
                for jj, v in enumerate(row, 1):
                    c = ws.cell(row=r0 + ii, column=jj, value=v)
                    c.font = body_font
                    c.border = border
                    c.alignment = Alignment(horizontal='center' if jj > 1 else 'left',
                                            vertical='center')
            if widths:
                for jj, wdt in enumerate(widths, 1):
                    ws.column_dimensions[get_column_letter(jj)].width = wdt
            return r0 + len(rows)

        # 1 截面参数（总温总压 + 静温静压）
        ws = wb.active
        ws.title = '截面参数'
        def fp(v):
            return dash if v is None else round(v / 1000, 2)
        def ft(v):
            return dash if v is None else round(v, 2)
        rows = [
            ['0', '远前方', ft(d['T0t']), fp(d['p0t']), ft(d['T0']), fp(d['p0']), round(1 + d['B'], 4), ''],
            ['1', '进气道出口', ft(d['T1']), fp(d['p1']), dash, dash, round(1 + d['B'], 4), ''],
            ['2', '风扇出口（内涵）', ft(d['T22']), fp(d['p22']), dash, dash, 1.0, ''],
            ['13', '风扇出口（外涵）', ft(d['T13']), fp(d['p13']), dash, dash, round(d['B'], 4), ''],
            ['21', '增压级出口', ft(d['T21']), fp(d['p21']), dash, dash, 1.0, ''],
            ['3', '高压压气机出口', ft(d['T3']), fp(d['p3']), dash, dash, 1.0, ''],
            ['4', '燃烧室出口', ft(d['T4']), fp(d['p4']), dash, dash, round(d['w4'], 4),
             'f = %.4f' % d['f']],
            ['4.5', '高压涡轮出口', ft(d['T45']), fp(d['p45']), dash, dash, round(d['w4a'], 4),
             'πHPT = %.3f' % d['pi_hpt']],
            ['5', '低压涡轮出口', ft(d['T5']), fp(d['p5']), dash, dash, round(d['w4c'], 4),
             'πLPT = %.3f' % d['pi_lpt']],
            ['9', '内涵喷管出口', ft(d['T9t']), fp(d['p9t']), ft(d['T9']), fp(d['p9']),
             round(d['w4c'], 4), 'M9 = %.2f，出口面积 %.4f m²' % (d['M9'], d['A9abs'])],
        ]
        if d['bypass_ok']:
            rows.append(['19', '外涵喷管出口', ft(d['T19t']), fp(d['p19t']), ft(d['T19']),
                         fp(d['p19']), round(d['B'], 4),
                         'M19 = %.2f，出口面积 %.4f m²' % (d['M19'], d['A19abs'])])
        else:
            rows.append(['19', '外涵喷管出口', dash, dash, dash, dash, 0.0, 'B = 0，无外涵'])
        table(ws, '设计点各截面参数（B = %.2f，T4* = %.0f K，H = %.2f km，Ma0 = %.2f）'
              % (d['B'], d['T4'], d['H'], d['Ma']),
              ['截面', '名称', '总温 T*/K', '总压 p*/kPa', '静温 T/K', '静压 p/kPa',
               '相对流量', '流量 kg/s', '备注'],
              [[r[0], r[1], r[2], r[3], r[4], r[5], r[6],
                round(r[6] * d['m_core'], 2), r[7]] for r in rows],
              [8, 22, 12, 13, 12, 13, 10, 12, 34],
              note='“—”表示该站没有对应的静/总量（0、9、19 站列出静参数）；'
                   '压力单位 kPa，面积为喷管出口截面积。')

        # 2 性能汇总
        ws2 = wb.create_sheet('性能汇总')
        def g(v, f='%.4f'):
            return dash if v is None else round(v, len(f.split('.')[-1]))
        rows2 = [
            ['总推力 F', round(d['F_total'] / 1000, 2), 'kN'],
            ['单位推力 Fs', round(d['Fs'], 2), 'N/(kg/s)'],
            ['单位耗油率 sfc', round(d['sfc'], 4), 'kg/(N·h)'],
            ['燃油流量', round(d['fuel'], 3), 'kg/s'],
            ['总空气流量', round(d['qm'], 2), 'kg/s'],
            ['内涵流量', round(d['m_core'], 2), 'kg/s'],
            ['外涵流量', round(d['m_all'] - d['m_core'], 2), 'kg/s'],
            ['内涵喷管出口面积 A9', round(d['A9abs'], 4), 'm²'],
            ['外涵喷管出口面积 A19',
             g(d['A19abs'] if d['bypass_ok'] else None), 'm²'],
            ['内涵净推力', round(d['core_net'] / 1000, 3), 'kN'],
            ['外涵净推力', round(d['bypass_net'] / 1000, 3), 'kN'],
            ['内涵净推力占比', round(d['core_share'] * 100, 1), '%'],
            ['内涵喷管出口速度', round(d['V9'], 2), 'm/s'],
            ['外涵喷管出口速度', g(d['V19']), 'm/s'],
            ['内涵喷管落压比', round(d['npr9'], 3), '—'],
            ['外涵喷管落压比', g(d['npr19'], '%.3f'), '—'],
            ['油气比', round(d['f'], 4), '—'],
            ['总增压比', round(d['pi_total'], 2), '—'],
            ['高压涡轮落压比', round(d['pi_hpt'], 3), '—'],
            ['低压涡轮落压比', round(d['pi_lpt'], 3), '—'],
        ]
        if j is None:
            rows2 += [['涡喷方案（B = 0）', '未完成：' + self.res.get('turbojet_err', ''), '']]
        else:
            rows2 += [
                ['涡喷方案单位推力（同参数 B=0 对照）', round(j['Fs'], 2), 'N/(kg/s)'],
                ['涡喷方案单位耗油率', round(j['sfc'], 4), 'kg/(N·h)'],
                ['涡喷方案总推力（同流量）', round(j['Fs'] * d['qm'] / 1000, 2), 'kN'],
            ]
        table(ws2, '设计点性能', ['项目', '数值', '单位'], rows2, [32, 16, 14],
              note='涡喷一栏为“同部件参数下 B=0”的对照，不代表独立方案。')

        for key, title, axis, condition in [
            ('speed', '速度特性', 'Ma0', f"H = {d['H']:.2f} km"),
            ('alt', '高度特性', 'H/km', f"Ma0 = {d['Ma']:.2f}"),
        ]:
            sheet = wb.create_sheet(title)
            rows = []
            for rec in self.res[key]:
                if not rec['ok']:
                    rows.append([rec['x'], '不可行'] + [dash] * 10 + [rec['reason']])
                    continue
                r = rec['r']
                rows.append([rec['x'], r['mode'], round(r['THRUST'] / 1000, 2),
                             round(r['Fs'], 2), round(r['sfc'], 5), round(r['m_all'], 2),
                             round(r['B'], 4), r['T4'], r['area_resid'] if d['bypass_ok'] else dash,
                             *r.get('residuals', (dash, dash, dash)), r['note']])
            table(sheet, f"{title}（{condition}）",
                  [axis, '模式', '推力/kN', 'Fs', 'sfc', '空气流量 kg/s', '涵道比 B',
                   'T4*/K', '外涵面积残差/m²', 'R1', 'R2', 'R3', '说明'],
                  rows, [10, 14, 12, 12, 12, 16, 12, 10, 22, 16, 16, 16, 80],
                  note='matched 三变量经验匹配，area_only 仅匹配面积，approx 固定涵道比近似，single 无外涵')
            for row in sheet.iter_rows(min_row=4, min_col=9, max_col=12):
                for cell in row:
                    cell.number_format = '0.0000E+00'

        # 5 参数影响
        ws5 = wb.create_sheet('参数影响')
        rr = 1
        for title, key, lab in [('涵道比 B', 'sweep_B', 'B'),
                                ('涡轮前温度 T4*', 'sweep_T4', 'T4*/K'),
                                ('总增压比 πΣ', 'sweep_opr', 'πΣ'),
                                ('风扇增压比 πfan', 'sweep_pf', 'πfan'),
                                ('飞机引气 β/%', 'sweep_beta', 'β/%')]:
            rows = []
            for rec in self.res[key]:
                if rec['ok']:
                    rows.append([round(rec['x'], 3), round(rec['r']['Fs'], 1),
                                 round(rec['r']['sfc'], 4), '有效'])
                else:
                    rows.append([round(rec['x'], 3), dash, dash,
                                 '不可行：' + rec['reason'][:40]])
            rr = table(ws5, title, [lab, 'Fs', 'sfc', '状态'], rows,
                       [16, 12, 12, 40], start=rr) + 3

        # 6 效率敏感性
        ws6 = wb.create_sheet('效率敏感性')
        rows6 = []
        for e in self.res['eff']:
            if e.get('ok'):
                rows6.append([e['name'], round(e['dsfc'], 4), round(e['dFs'], 4), ''])
            else:
                rows6.append([e['name'], dash, dash, e.get('reason', '')])
        table(ws6, '部件效率提高 1 个百分点的敏感度（固定输入，非等推力口径）',
              ['部件', 'Δsfc/%', 'ΔFs/%', '状态'], rows6, [20, 12, 12, 40])

        # 7 曲线
        ws7 = wb.create_sheet('曲线')
        from io import BytesIO
        for idx, (name, fn) in enumerate(charts_gui.CHARTS):
            try:
                img = fn(self.res)
            except Exception as exc:
                raise ValueError(f'{name}绘制失败，无法完整导出：{exc}') from exc
            stream = BytesIO()
            img.save(stream, 'PNG')
            stream.seek(0)
            xi = XLImage(stream)
            k = 640.0 / img.size[0]
            xi.width, xi.height = 640, int(img.size[1] * k)
            col = 1 if idx % 2 == 0 else 12
            row = 2 + (idx // 2) * 26
            ws7.add_image(xi, '%s%d' % (get_column_letter(col), row))
            ws7.cell(row=row - 1, column=col, value=name).font = Font(
                name='微软雅黑', size=11, bold=True)

        wb.save(path)


def main():
    app = App()
    app.mainloop()


if __name__ == '__main__':
    main()
