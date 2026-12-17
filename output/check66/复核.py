"""用法 python 复核.py 原压缩包路径 原PDF路径。需要 PyMuPDF，结果保存在脚本所在目录。
两份输入按 SHA256 锁定本次核验的版本。脚本只在临时目录加载核验过的原包计算文件。
表值根据 PDF 逐项转录，图像用 PDF 原始像素坐标标定。"""
import sys, math, zipfile, tempfile, hashlib, csv, base64, ast, collections, html
from pathlib import Path
import pymupdf
out=Path(__file__).resolve().parent
zpath,pdfpath=map(Path,sys.argv[1:3])
hashes=[hashlib.sha256(x.read_bytes()).hexdigest().upper() for x in [zpath,pdfpath]]
if hashes!=['93C58BBD7FC7A63748EBA2E261561056D8064A1D6FB957599F21AFCB5C169214','C43C52358477C9EDDD71DE6A93E3D5FE79CC4F2FEE496F9D5B808A209F3B8F00']:
    raise ValueError('文件版本与本次核验不一致')
temp=tempfile.TemporaryDirectory()
root=Path(temp.name)
with zipfile.ZipFile(zpath) as z:
    for a in z.infolist():
        name=a.filename.split('/')[-1]
        if name in ['core.py','enthalpy.py','test_book.py','core2.py','validate_engines.py']:
            (root/name).write_bytes(z.read(a))
sys.path.insert(0,str(root))
import core as c, test_book as tb
assert Path(c.__file__).parent==root and Path(c._enth.__file__).parent==root
pdf=pymupdf.open(pdfpath)
p=c.default_params()
def calc(**q): return c.run_point(dict(p,**q))
d=calc()
allr=c.build_all(p)
od=c.OffDesign(p)
def pct(a,b):return (a/b-1)*100
def dia(area):return (4*area/math.pi)**.5
def eq(**q):
    lo,hi=1600,2100
    assert calc(**q,T4=lo)['F_total']<d['F_total']<calc(**q,T4=hi)['F_total']
    for _ in range(48):
        t=(lo+hi)/2
        r=calc(**q,T4=t)
        if r['F_total']>d['F_total']:hi=t
        else:lo=t
    assert abs(r['F_total']-d['F_total'])<1e-6
    return t,r['sfc']
rows=[]
def comp(table,x,keys,old,vals,note=''):
    old=old.split()
    keys=keys.split()
    assert len(old)==len(vals)==len(keys),(table,x,old,keys,vals)
    for k,o,v in zip(keys,old,vals):
        if o=='—' or v is None:
            ok=o=='—' and v is None
            delta=''
        else:
            dec=len(o.partition('.')[2])
            delta=v-float(o)
            ok=abs(delta)<=.5*10**-dec+1e-12
        rows.append([table,str(x),k,o,'无解' if v is None else f'{v:.10g}',f'{delta:.8g}' if delta!='' else '', '一致' if ok else '差异',note])
def lines(txt):
    for line in txt.strip().splitlines():
        a,b=line.split(maxsplit=1)
        yield float(a),b
def save(name,header,body):
    with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(header);w.writerows(body)
comp('1-1','设计','H Ma T0 p0 T*0 p*0 a0 V0 B T*45 OPR','11.32 0.80 216.7 21582 244.44 32899 295.0 236.06 6.64 1798 36.00',[p['H'],p['Ma'],d['T0'],d['p0'],d['T0t'],d['p0t'],d['V0']/.8,d['V0'],p['B'],p['T4'],d['pi_total']])
ks='sig_i eta_fan eta_lpc eta_hpc eta_hpt eta_lpt sig_b eta_b sig_byp sig_e sig_e2 eta_hpm eta_lpm eta_mp d1'
comp('2-1','输入',ks,'0.99 0.90 0.89 0.87 0.90 0.91 0.96 0.99 0.98 0.99 0.99 0.99 0.99 0.98 0.05',[p[k] for k in ks.split()])
book=calc(**tb.BOOK)
kk='T3 p3 pi_hpt T45 V9 Fs sfc'
bv=[book[k] for k in kk.split()]
comp('2-2','程序列',kk,'607.3 886638 3.7360 898.4 542.54 559.56 0.10293',bv)
comp('2-2','偏差/%',kk,'0.05 0.00 0.34 -0.07 -0.01 -0.35 0.13',[pct(v,b) for v,b in zip(bv,[607,886594,3.724,899,542.6,561.5,.10280])],'按程序未舍入值与表中教材值计算')
stations='0 2 22 13 21 3 45 4a 5 4c 6 9 19'.split()
ts=[d['T'+k] for k in '0 1 22 13 21 3 4 4a 45 4c 5 9 19'.split()]
ps=[d['p'+k] for k in '0 1 22 13 21 3 4 4 45 45 5 9 19'.split()]
for i,x in enumerate(stations):
    t='216.70 244.44 296.63 296.63 354.41 757.78 1798.00 1739.13 1374.07 1338.90 943.39 809.77 247.19'.split()[i]
    pk='21.6 32.6 60.3 59.0 105.4 1172.5 1125.6 1125.6 386.0 386.0 79.4 42.5 30.9'.split()[i]
    note='静参数' if x in ['0','9','19'] else '总参数'
    comp('2-3',x,'T/K p/kPa',t+' '+pk,[ts[i],ps[i]/1000],note+'，两列报告值相同，只计一次')
    if i<11:
        pa='21582 32570 60254 59049 105445 1172547 1125645 1125645 385971 385971 79357'.split()[i]
        comp('4-2',x,'T/K p/Pa',('216.7' if i==0 else t)+' '+pa,[ts[i],ps[i]],note)
jet=calc(**dict(tb.BOOK,H=11.32,Ma=.8,T4=1798,sig_i=.99,qm=16.49))
for x,k,old in zip('2 3 4 5 9'.split(),['1','3','4','45','9'],['244.44 31912','485.61 279229','1798.00 268060','1588.42 150718','1363.45 81443']):
    comp('3-1',x,'T/K p/Pa',old,[jet['T'+k],jet['p'+k]],'按第3章覆盖 test_book.BOOK')
comp('式3','任务涡喷','f ΔT/K πT V9 F/kN sfc','0.03947 209.7 1.779 721.4 14.74 0.15626',[jet['f'],1798-jet['T45'],jet['pi_hpt'],jet['V9'],jet['F_total']/1000,jet['sfc']],'按第3章覆盖 test_book.BOOK')
comp('4-3','设计','OPR 内涵流量 总流量 燃油流量 F/kN Fs sfc','36.00 16.49 126.0 0.472 24.98 198.28 0.06798',[d['pi_total'],d['m_core'],126,d['fuel'],d['F_total']/1e3,d['Fs'],d['sfc']])
comp('4-3','分量','内涵/kN 外涵/kN','12.79 41.94',[d['core_net']/1000,d['bypass_net']/1000],'按式4-25、4-26的净推力定义比较。表值对应毛推力')
comp('4-3','其余','A9 A19 πHPT πLPT 内涵净占比/%','0.1654 0.7982 2.916 4.864 35.6',[d['A9abs'],d['A19abs'],d['pi_hpt'],d['pi_lpt'],100*d['core_share']])
comp('式4','4-1至4-13','T2 p2 p22 T22 wfan p13 T13 p21 T21 p3 T3 wbp whpc p45 T45 f χb','244.44 32570 60254 296.63 52.45 59049 296.63 105444 354.41 1172547 757.78 58.08 405.38 1125645 1798 0.03214 0.890',[d[k] for k in 'T1 p1 p22 T22 w_fan p13 T13 p21 T21 p3 T3 w_lpc w_hpc p4 T4 f w3a'.split()])
comp('式4','4-14至4-20','χ45 χ4a T4a ΔTHPT T5 πHPT p5 χ4c T4c ΔTLPT T6 πLPT p6','0.9191 0.9691 1739.16 364.88 1374.28 2.9145 386219 1.0191 1339.12 395.33 943.80 4.8576 79508',[d['w4'],d['w4a'],ts[7],ts[7]-ts[8],ts[8],d['pi_hpt'],ps[8],d['w4c'],ts[9],ts[9]-ts[10],ts[10],d['pi_lpt'],ps[10]])
comp('式4','4-21至4-27','内涵落压比 外涵落压比 p9 p19 V9 V19 内涵排气流量 外涵流量 Fc/kN Fb/kN sfc','3.647 2.709 42534 30883 556.09 315.15 16.807 109.51 8.915 16.085 0.06798',[d[k] for k in 'npr9 npr19 p9 p19 V9 V19'.split()]+[d['m_core']*d['w4c'],126-d['m_core'],d['core_net']/1000,d['bypass_net']/1000,d['sfc']])
comp('回代','第8、15页','NLP NHP B F/kN sfc','1.000000 1.000000 6.6400 24.999 0.069107',[(r:=od.solve(11.32,.8,1798))['NLP'],r['NHP'],r['B'],r['THRUST']/1000,r['sfc']])
comp('表2-3注','第9页','F/内涵流量 sfc','1515.83 0.069107',[d['F'],d['sfc']])
comp('5-1','内外涵','A9 D9/mm A19 D19/mm','0.1654 459 0.7982 1008',[d['A9abs'],dia(d['A9abs'])*1000,d['A19abs'],dia(d['A19abs'])*1000])
for m,o in lines("""10 15.2 0.36 1.25 76
15 22.7 0.44 1.53 115
20 30.3 0.51 1.76 153
25 37.9 0.56 1.97 191
30 45.5 0.62 2.16 229"""):
    r=calc(qm=m*7.64)
    comp('5-2',m,'F/kN D9/m Dfan/m 总流量',o,[r['F_total']/1e3,dia(r['A9abs']),dia(r['m_all']/.347/180),r['m_all']],'ρ=0.3470，轴向速度180 m/s')
series={}
resids=[]
for table,label,keys,data in [
('6-1','speed','V0 F/kN Fs sfc B',"""0 0.0 35.31 365.6 0.03902 6.548
0.2 59.0 30.62 311.5 0.04564 6.554
0.4 118.0 27.63 266.7 0.05275 6.569
0.6 177.0 25.88 229.8 0.06020 6.593
0.8 236.1 24.98 198.3 0.06798 6.640
0.9 265.6 24.71 183.8 0.07206 6.686"""),
('6-2','alt','F/kN Fs sfc B',"""0 49.90 124.0 0.07737 8.805
2 47.26 140.2 0.07506 8.000
4 43.28 155.0 0.07322 7.455
6 38.60 168.6 0.07162 7.081
8 33.62 181.3 0.07012 6.834
11.32 24.98 198.3 0.06798 6.640
15 13.98 198.3 0.06798 6.640"""),
('6-3','throttle','F/kN Fs sfc B NLP NHP',"""1798 24.98 198.3 0.06798 6.640 1.0000 1.0000
1700 21.84 181.7 0.06657 6.749 0.9426 1.0111
1600 18.59 162.9 0.06520 6.979 0.8835 1.0156
1500 15.28 141.7 0.06395 7.425 0.8235 1.0082
1450 13.60 129.9 0.06353 7.783 0.7931 0.9977
1400 11.88 117.2 0.06325 8.289 0.7620 0.9809""")]:
    series[table]={}
    for x,o in lines(data):
        r=next(v['r'] for v in allr[label] if v['x']==x)
        assert r['mode']=='matched'
        resids+=list(map(abs,r['residuals']))
        r['F/kN']=r['THRUST']/1000
        comp(table,x,keys,o,[r[k] for k in keys.split()],'三变量匹配收敛')
        series[table][x]=r
env=[]
for h in [0,3,6,9,11.32,13,15]:
    prev=None
    for ma in [0,.2,.4,.6,.8,.95]:
        r=od.solve(h,ma,1798,x0=prev)
        prev=[r[k] for k in ['NLP','NHP','B']]
        env.append([h,ma,r['THRUST']/1e3,r['Fs'],r['sfc'],*prev,max(map(abs,r['residuals']))])
save('图6-1_包线.csv',['H/km','Ma','F/kN','Fs','sfc','NLP','NHP','B','最大绝对残差'],env)

bs={};temps={}
for b,o in lines("""3 19.23 291.6 0.08830
3.5 20.10 270.9 0.08448
4 20.95 254.1 0.08105
4.5 21.78 240.1 0.07798
5 22.58 228.2 0.07521
5.5 23.36 217.9 0.07272
6 24.10 208.7 0.07049
6.64 24.98 198.3 0.06798
7.5 26.05 185.9 0.06519
8 26.60 179.2 0.06386
9 27.46 166.5 0.06185
10 27.92 153.9 0.06084"""):
    r=bs[b]=calc(B=b,qm=d['m_core']*(1+b))
    comp('7-1',b,'F/kN Fs sfc OPR T3',o+' 36.00 757.8',[r['F_total']/1000,r['Fs'],r['sfc'],r['pi_total'],r['T3']],'固定内涵流量 126/7.64 kg/s')
for t,o in lines("""1400 14.86 117.9 0.06634 0.01866 574.7
1450 17.44 138.4 0.06141 0.02027 620.9
1500 19.11 151.7 0.06052 0.02188 667.2
1550 20.44 162.3 0.06089 0.02356 713.5
1600 21.59 171.3 0.06180 0.02525 759.8
1650 22.58 179.2 0.06307 0.02695 806.1
1700 23.47 186.3 0.06457 0.02868 852.4
1750 24.28 192.7 0.06626 0.03044 898.8
1798 24.98 198.3 0.06798 0.03214 943.4
1850 25.69 203.9 0.06996 0.03402 991.7
1900 26.33 209.0 0.07193 0.03584 1038.2"""):
    r=temps[t]=calc(T4=t)
    comp('7-2',t,'F/kN Fs sfc f T6',o,[r['F_total']/1000,r['Fs'],r['sfc'],r['f'],r['T5']])
def pr(a,f=1.85):return calc(pi_fan=f,pi_hpc=a/(f*p['pi_lpc']))
oprs=[26,32,36,40,44,48,52,56,60]
grid={}
for pf,o in lines("""1.45 0.08501 0.08172 0.07981 0.07770 0.07570 0.07384 0.07221 0.07104 0.07051
1.55 0.08055 0.07739 0.07557 0.07359 0.07174 0.07008 0.06868 0.06782 0.06775
1.65 0.07712 0.07408 0.07233 0.07049 0.06881 0.06735 0.06622 0.06574 0.06629
1.75 0.07447 0.07153 0.06986 0.06816 0.06666 0.06542 0.06461 0.06461 0.06600
1.85 0.07241 0.06958 0.06798 0.06644 0.06513 0.06416 0.06373 0.06435 0.06715
1.95 0.07084 0.06812 0.06660 0.06522 0.06414 0.06349 0.06355 0.06509 0.07142
2.05 0.06969 0.06707 0.06564 0.06446 0.06365 0.06340 0.06414 0.06754 —"""):
    grid[pf]=[pr(a,pf)['sfc'] for a in oprs]
    comp('7-3',pf,' '.join(f'πΣ={a}' for a in oprs),o,grid[pf],'固定增压级1.75，按目标压比反算高压压气机压比')
eff={}
for k,minus,plus in [
('eta_lpt','-0.889 0.897 15 1.699','0.779 -0.773 -14 -1.562'),
('eta_hpt','-0.555 0.558 10 1.074','0.499 -0.497 -9 -0.990'),
('eta_fan','-0.812 0.437 14 1.170','0.710 -0.351 -13 -1.071'),
('eta_hpc','-1.062 -0.085 18 0.899','0.962 0.115 -17 -0.839'),
('eta_lpc','-0.319 -0.032 6 0.271','0.297 0.033 -5 -0.254')]:
    for sign,o in [(-3,minus),(3,plus)]:
        q={k:p[k]*(1+sign/100)}
        r=calc(**q);t,s=eq(**q)
        eff[k,sign]=pct(s,d['sfc'])
        comp('7-4',f'{k} {sign:+}%', 'ΔF% 等温Δsfc% 等推力ΔT/K 等推力Δsfc%',o,[pct(r['F'],d['F']),pct(r['sfc'],d['sfc']),t-1798,eff[k,sign]],'效率相对扰动，等推力用二分法调温')
bleed={}
for a,o in lines("""0 26.65 6.59 0.07095 1682 0.06602
0.04 26.03 4.11 0.06970 1726 0.06678
0.08 25.36 1.43 0.06853 1773 0.06757
0.12 24.63 -1.49 0.06746 1824 0.06841
0.16 23.82 -4.71 0.06654 1880 0.06928
0.20 22.92 -8.32 0.06582 1942 0.07021"""):
    q=dict(d1=a/2,d2=a/2)
    r=calc(**q);t,s=eq(**q)
    bleed[a]=(r,s)
    comp('7-5',a,'F/kN ΔF% 等温sfc 等推力T/K 等推力sfc',o,[r['F_total']/1000,pct(r['F'],d['F']),r['sfc'],t,s],'δ1=δ2=总冷却比例/2，β保持1%')
couple={}
for b,o in lines("""4 0.06717 0.07156 0.07626 0.08105 0.08365 0.08616
5 0.06329 0.06680 0.07089 0.07521 0.07758 0.07990
5.5 0.06195 0.06492 0.06866 0.07272 0.07498 0.07719
6 0.06101 0.06335 0.06670 0.07049 0.07263 0.07474
6.64 0.06052 0.06180 0.06457 0.06798 0.06996 0.07193
7.5 0.06212 0.06061 0.06238 0.06519 0.06692 0.06869
8.5 — 0.06119 0.06085 0.06274 0.06413 0.06563"""):
    for t,v in zip([1500,1600,1700,1798,1850,1900],o.split()):
        note=''
        try:s=calc(B=b,T4=t)['sfc']
        except ValueError as e:s=None;note=str(e)
        couple[b,t]=s
        comp('7-7',b,str(t)+'K',v,[s],note)
for k,o in [('B','2.65 1.84 -2.51 -1.70'),('T4','-5.51 -4.63 4.79 5.10'),('pi_hpc','0.25 0.83 -0.26 -0.79'),('eta_lpt','-1.55 1.58 1.25 -1.23'),('d1','0.36 0.20 -0.37 -0.20')]:
    vals=[]
    for scale in [.95,1.05]:
        q={k:p[k]*scale}
        if k=='d1':q['d2']=p['d2']*scale
        r=calc(**q)
        vals.extend(pct(r[key],d[key]) for key in ['Fs','sfc'])
    comp('7-10',k,'负扰动ΔFs% 负扰动Δsfc% 正扰动ΔFs% 正扰动Δsfc%',o,vals,'相对变化±5%，总压比由高压压气机调节，冷却气两路同步变化')
cfm=calc(H=10.668,B=6.6,pi_lpc=1.7,pi_fan=1.7,pi_hpc=38.3/1.7**2,qm=152)
comp('8-2','CFM56-5C2','F/kN sfc','28.75 0.07024',[cfm['F_total']/1e3,cfm['sfc']],'按报告假设内涵流量20 kg/s')
src=ast.parse((root/'validate_engines.py').read_text(encoding='utf8'))
eng,t4=[ast.literal_eval(n.value) for n in src.body if isinstance(n,ast.Assign)][:2]
engineRows=[]
for (name,_,b,a,f,ref,_),o in zip(eng,['0.0394 7.4','0.0417 10.4','0.0409 5.8','0.0371 2.4','0.0325 -5.5','0.0331 -2.3','0.0304 -8.1','0.0315 0.8']):
    q=dict(H=0,Ma=0,B=b,T4=t4[name],pi_fan=f,pi_lpc=1.70,pi_hpc=a/(f*1.70))
    s1=calc(**q)['sfc']
    s2=calc(**q,eta_fan=.895,eta_lpc=.885,eta_hpc=.865,eta_hpt=.895,eta_lpt=.905)['sfc']
    for title,s in [('8-3（表2-1效率）',s1),('8-3（研究脚本效率）',s2)]:
        comp(title,name,'sfc 偏差%',o,[s,pct(s,ref)],'主程序定比热核心，使用研究脚本的估计温度、压比与参考值')
    engineRows.append([name,b,a,f,t4[name],ref,s1,pct(s1,ref),s2,pct(s2,ref)])
save('表8-3_输入对照.csv',['机型','B','OPR','风扇压比','假定T/K','参考sfc','表2-1效率sfc','偏差/%','研究脚本效率sfc','偏差/%'],engineRows)
change=lambda a,b:pct(a['sfc'],b['sfc'])
rise=lambda a,b:pct(a['F_total'],b['F_total'])
comp('7-6','B 3→10','ΔF% Δsfc%','45.1 -31.1',[rise(bs[10],bs[3]),change(bs[10],bs[3])])
comp('7-6','1500→1900 K','ΔF% 最低耗油率采样温度','77.2 1550',[rise(temps[1900],temps[1500]),min(temps,key=lambda x:temps[x]['sfc'])])
comp('7-6','总压比26→60','Δsfc%','-7.3',[change(pr(60),pr(26))])
comp('7-6','风扇1.45→2.05','Δsfc%','-17.8',[change(pr(36,2.05),pr(36,1.45))])
comp('7-6','部件效率下降3%','最小代价% 最大代价%','0.22 1.40',[eff['eta_lpc',-3],eff['eta_lpt',-3]])
comp('7-6','冷却0→20%','ΔF% 等推力Δsfc%','-14.0 1.1',[rise(bleed[.2][0],bleed[0][0]),pct(bleed[.2][1],bleed[0][1])])
comp('7-8','效率提高3%','低涡% 风扇% 高涡% 高压压气机% 增压级%','-1.56 -1.07 -0.99 -0.84 -0.25',[eff[k,3] for k in ['eta_lpt','eta_fan','eta_hpt','eta_hpc','eta_lpc']])
comp('7-8','循环变化','总压比36→48% 总压比48→60% B至10% 温度至1900K%','-3.90 6.80 -10.49 3.75',[change(pr(48),pr(36)),change(pr(60),pr(48)),change(bs[10],d),change(temps[1900],d)])
comp('7-9','收益','B至10% 温度1500至1798% 总压比36→48% 风扇1.85→2.05%','-10.5 12.3 -5.6 -3.4',[change(bs[10],d),change(d,temps[1500]),change(pr(48),pr(36)),change(pr(36,2.05),pr(36))])
headers=['表或公式','工况或站位','参数','PDF值','原码复算','复算减PDF','显示精度核对','条件与说明']
save('逐项对照.csv',headers,rows)
counts=collections.defaultdict(lambda:[0,0])
for a in rows:
    counts[a[0]][0]+=int(a[6]=='一致')
    counts[a[0]][1]+=1
for k,n in counts.items():print(k,n)
print('非设计点最大残差',max(resids))
print('总计',len(rows))
print('图6-1最大残差',max(v[-1] for v in env))

# 原图轴线与网格标定，坐标为 PDF 嵌入图片中的像素
points=collections.defaultdict(list)
def mark(id,x,y,tip):
    points[id].append((x,y,tip))
for i,(x,t) in enumerate(zip(stations,ts[:11])):
    mark(129,217+i*88.25,546-.243*t,f'{x} 站 · {t:.2f} K')
for h,m,f,*_ in env:
    mark(137,191+1003*m,658.5-f*5.11,f'{h:g} km · Ma {m:g} · {f:.3f} kN')
for h,r in series['6-2'].items():
    x=173+953*h/15
    for k,y in [('F/kN',411-6.38*r['F/kN']),('Fs',73+4.296*(200-r['Fs'])),('sfc',595+20765*(.075-r['sfc']))]:
        mark(139,x,y,f'{h:g} km · {k} {r[k]:.6g}')
for t,r in series['6-3'].items():
    x=173+953*(t-1400)/398
    for k,y in [('F/kN',411-12.72*r['F/kN']),('NLP',102+1156*(1-r['NLP'])),('sfc',551.5+38400*(.068-r['sfc']))]:
        mark(141,x,y,f'{t:g} K · {k} {r[k]:.6g}')
    mark(143,173+922*(t-1400)/398,73+(8.5-r['B'])*221.3,f"{t:g} K · B {r['B']:.4f}")
for b,r in bs.items():
    x=173+945*(b-3)/7
    mark(145,x,105.5+15580*(.09-r['sfc']),f"B {b:g} · sfc {r['sfc']:.5f}")
    mark(145,x,105.5+3.116*(300-r['Fs']),f"B {b:g} · Fs {r['Fs']:.2f}")
for t,r in temps.items():
    x=173+945*(t-1400)/500
    mark(147,x,579+37500*(.060-r['sfc']),f"{t:g} K · sfc {r['sfc']:.5f}")
    mark(147,x,174+4.73*(200-r['Fs']),f"{t:g} K · Fs {r['Fs']:.2f}")
for f,values in grid.items():
    for a,s in zip(oprs,values):
        if f==1.85:
            mark(149,191+953*(a-26)/34,110+23500*(.085-s),f'风扇 1.85 · πΣ {a} · sfc {s:.5f}')
for i,k in enumerate(['eta_lpt','eta_fan','eta_hpt','eta_hpc','eta_lpc']):
    for sign in [-3,3]:
        mark(152,718.5+168.7*eff[k,sign],105+76.5*i+(30 if sign==3 else 0),f'{k} {sign:+}% · Δsfc {eff[k,sign]:+.3f}%')
for a,(r,s) in bleed.items():
    x=173+945*a/.2
    mark(154,x,127.5+83500*(.071-r['sfc']),f"冷却气 {a:.0%} · 等温 sfc {r['sfc']:.5f}")
    mark(154,x,151+14.46*(210-r['Fs']),f"冷却气 {a:.0%} · 等温 Fs {r['Fs']:.2f}")
for (b,t),s in couple.items():
    if s is not None:mark(156,207+929*(b-4)/4.5,719+20700*(.06-s),f'B {b:g} · {t} K · sfc {s:.5f}')
for a in engineRows:
    mark(172,268+138.6*(a[1]-5),383-20.15*a[-1],f'{a[0]} · {a[-1]:+.2f}%')

info=[
(128,'4-1','13','T–s 图','需重画','压缩段和加热段的主要温度与表 4-2 相符。图例把 5→6 画成喷管膨胀，实际应包含 5→4c 的掺混与 4c→6 的低压涡轮膨胀。9 站只有标号，没有从 6 到 9 的连线。9 站静温为 809.77 K，总温为 943.39 K。原包未输出熵，横轴无法唯一复算。'),
(129,'4-2','13','站位温度','标注问题','11 个温度点与表 4-2 相符。0 站 216.7 K 是静温，来流总温为 244.44 K。建议横轴直接标实际站号，区分外涵 13 站和内涵 21 站，避免误读为串联。'),
(137,'6-1','15','七个高度的速度特性','数据相符','按图中点位取 Ma 0、0.20、0.40、0.60、0.80、0.95，每条曲线以低马赫数解延续。42 个点均收敛。设计点在紫线 Ma 0.80、24.984 kN，文字下移到了较低两条曲线之间。横轴 0.25、0.75 刻度显示成 0.2、0.8，应多保留一位。'),
(139,'6-2','16','高度特性','数据相符','净推力、单位推力与耗油率的 21 个点均吻合。0 到 15 km 的净推力由 49.90 降至 13.98 kN。第 31 页把起止值写反。耗油率刻度宜保留 4 位小数。'),
(141,'6-3','17','定几何节流','数据相符','6 个温度下的净推力、低压换算转速与耗油率均吻合。表列最低耗油率为 1400 K 的 0.06325，1500 K 为 0.06395。原图和表均未列出低于 1400 K 的点。'),
(143,'6-4','18','节流时的涵道比','数据相符','随温度从 1798 K 降到 1400 K，涵道比由 6.640 增至 8.289，6 点均匹配。'),
(145,'7-1','19','涵道比扫描','图题需改','绿线是耗油率，红线是单位推力 Fs，图题应写“涵道比对单位推力与耗油率的影响”。表 7-1 的总推力按固定内涵流量计算，B 从 3 到 10 时由 19.23 升至 27.92 kN。若固定总流量 126 kg/s，将由 36.74 降至 19.39 kN。'),
(147,'7-2','20','固定压比下的温度扫描','图题需改','红线仍为单位推力。11 个采样温度中，最低耗油率为 1500 K 的 0.06052。1550 K 为 0.06089，正文的 0.06543 与两者均不符。左轴实际间隔为 0.0025，宜保留四位小数。'),
(149,'7-3','21','风扇压比与总压比','无法复现','为便于辨认，仅叠加风扇压比 1.85 的原码结果，请与紫线比较。全部 63 个组合见数值明细。总压比 60 处，报告 0.06715，原码 0.06239。风扇压比 2.05、总压比 60 处，报告留空，原码可算得 0.06063。'),
(152,'7-4','23','部件效率扰动','图例遮挡','等推力下的 10 个条形端点按表 7-4 复算。右上图例遮住第一根红条和部分数值，低压涡轮效率相对下降 3% 时，耗油率应增加 1.699%。其余可见条形与复算相符。'),
(154,'7-5','24','冷却引气','图题错误','图中绿线按固定 1798 K 计算，由 0.07095 降至 0.06582。红线为这一条件下的单位推力。若保留“等推力”图题，绿线应改成由 0.06602 升至 0.07021，红线可改画所需燃烧室出口总温。'),
(156,'7-6','25','涵道比与温度','数据相符','41 个有效点吻合。B=8.5、1500 K 触发原码的内涵喷管落压比过小检查，报错值为 0.85。图中 B 上限仅 8.5，无法据此确定 1798 K 的最优 B 大于 10。'),
(172,'8-1','30','八型发动机复算偏差','有条件相符','标记采用研究脚本中的效率和估计温度，主程序定比热核心复算。图值与表 8-3 相符，但正文所列偏差范围错误。不同机型之间的折线有多次反向，不能单独证明偏差来源。')]
def matrix(head,rr):
    return '<div class="scroll"><table><thead><tr>'+''.join(f'<th>{v}</th>' for v in head)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{v}</td>' for v in row)+'</tr>' for row in rr)+'</tbody></table></div>'
def card(id,num,page,title,state,note):
    pix=pymupdf.Pixmap(pdf,id)
    src=base64.b64encode(pix.tobytes('png')).decode()
    svg=f'<svg viewBox="0 0 {pix.width} {pix.height}">'
    if id==149:
        svg+='<polyline stroke="#db1465" fill="none" stroke-width="4" stroke-dasharray="9 6" points="'+' '.join(f'{x:.1f},{y:.1f}' for x,y,v in points[id])+'"/>'
    for x,y,tip in points[id]:
        svg+=f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8"><title>{html.escape(tip)}</title></circle>'
    sev='good' if state=='数据相符' else ('bad' if id in (128,149,154) else 'warn')
    return f'<article id="g{num}"><small class="{sev}">{state}</small><h3>图 {num}　{title} <em>第 {page} 页</em></h3><p>{note}</p><div class="plot"><img style="aspect-ratio:{pix.width}/{pix.height}" alt="PDF 图 {num}" src="data:image/png;base64,{src}">{svg}</svg></div></article>'
doc="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>学号 66 · 发动机课设原码复核</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f6fa;color:#172e43;font:16px/1.74 "Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
main,header>div{max-width:1120px;margin:auto;padding:20px 28px}
header{background:#112f45;color:#fff}header>div{padding-block:36px}header p{color:#d9edf6;margin-bottom:6px}
h1{font-size:clamp(26px,4vw,38px);line-height:1.32;margin:12px 0}h2{margin:30px 0 12px;font-size:23px}h3{margin:0 0 10px;font-size:19px}
p{margin:9px 0}strong{color:#a6371a}header b{color:#77dec9}a{color:#01696f;text-underline-offset:4px}nav{display:flex;flex-wrap:wrap;gap:6px 25px;font-weight:bold}
section,article,details,.scroll{background:white;border:1px solid #dbe3eb;border-radius:10px}section,article,details{scroll-margin-top:65px;padding:20px 24px;margin:14px 0}section>p+p{border-top:1px solid #e6ebf0;padding-top:12px}em{font-style:normal;color:#68798b;font-size:14px;font-weight:400}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:22px}.stats b{display:block;font-size:25px;color:#01696f}.stats div{padding:13px 18px;background:white;border-left:4px solid #03857b}
.scroll{overflow:auto;margin-block:12px}table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:8px 11px;text-align:left;border-bottom:1px solid #e9eef3;vertical-align:top}th{background:#e4edf3;white-space:nowrap}tr:nth-child(even){background:#f7fafc}
td:first-child{white-space:nowrap}summary{cursor:pointer;font-weight:bold}small{float:right;font-weight:bold;padding:3px 10px;border-radius:5px}
.good{background:#e0f6ef;color:#006b58}.warn{background:#fff0d8;color:#8b4c00}.bad{background:#ffe9e7;color:#aa321d}
.plot{position:relative;margin:12px auto 0;max-width:850px}.plot img,.plot svg{width:100%;display:block}.plot svg{position:absolute;top:0;left:0}circle{stroke:#d40864;fill:#fffb;stroke-width:3}circle:hover{fill:#f789af;cursor:crosshair}label{cursor:pointer}
#overlay:not(:checked)~article svg{display:none}.tools{position:sticky;top:0;z-index:1;background:#f4f6fa;padding:9px 0}#overlay{position:absolute;opacity:0}#overlay:checked+.tools label:before{content:"☑  "}#overlay:not(:checked)+.tools label:before{content:"☐  "}.tools label{color:#bf0357;font-weight:bold}#overlay:focus-visible+.tools label{outline:2px solid}
code{overflow-wrap:anywhere}footer{font-size:13px;color:#516478;margin-block:25px}
@media(max-width:720px){main,header>div{padding:16px}.stats{grid-template-columns:1fr 1fr}.stats b{font-size:19px}section,article,details{padding:14px}table{min-width:600px}small{float:none}h3{margin-top:7px}}
@media print{body{background:white;font-size:12px}header{background:white;color:black}header b,header p{color:black}article{break-inside:avoid}.tools,nav{display:none}table{font-size:11px}td,th{padding:5px}.plot{max-width:620px}}
</style><header><div><b>发动机原理课程设计　 /　 学号 66</b><h1>涡扇设计点与非设计点特性可复现<br>压比扫描与部分结论需要修订</h1>
<p>核对 35 页报告与原始压缩包。主程序使用定比热容循环和等温焓差查表法。实机性能和材料限制仍需独立资料。</p></div></header>
<main><nav><a href="#fix">优先修改</a><a href="#pr">压比扫描</a><a href="#charts">13 张原图叠加</a><a href="#details">逐项对照</a><a href="#scope">复算说明</a></nav>
<div class="stats"><div>额定净推力 / kN<b>24.9836</b></div><div>耗油率 / kg/(N·h)<b>0.0679834</b></div><div>表 6-1 至 6-3 一致项<b>94 / 94</b></div><div>表 7-3 一致项<b>4 / 63</b></div></div>
<h2 id="fix">优先修改</h2>"""
doc+=matrix(['PDF 位置','核验结果','建议改法'],[
['第 9–10 页 · 表 3-1','按第 3 章覆盖原包教材算例参数，单轴涡喷为 14.0266 kN、0.16450，报告为 14.74 kN、0.15626。','进气恢复系数 0.99 对应 32570 Pa，31912 Pa 对应 0.97。式 3-3 用简式，原程序有焓表时用查表法。先明确全部涡喷参数，再同步改表和第 9 章。'],
['第 11–12 页 · 表 4-3','12.7920 与 41.9353 kN 为毛推力。进气动量项合计 29.7437 kN。','若与式 4-25、4-26 一致，应填净推力 8.8988 与 16.0848 kN，内涵占 35.62%。也可保留毛推力并单列进气动量。'],
['第 8、9、15 页 · 回代','设计点与非设计点回代一致。文字的 24.999 kN、0.069107 不匹配。','统一为 24.984 kN、0.067983。按内涵流量折算为 1514.88 N/(kg/s)，按总流量为 198.28 N/(kg/s)。'],
['第 17、20、31 页 · 最低耗油率','定几何节流最低采样点 1400 K、0.06325。固定循环压比扫描最低采样点 1500 K、0.06052。','删去节流最低在 1500 K、固定压比最低在 1550 K 的说法。两者均限于各自列出的采样点。'],
['第 21–27 页 · 压比扫描','原始计算核在给定网格内没有出现报告描述的高压比回升。','重算表 7-3、图 7-3 和相关收益。若另有效率衰减或冷却修正，补充函数与输入后再验证。'],
['第 23–24 页 · 表图 7-5','表中 6 个推力值比固定总流量复算高约 0.015–0.021 kN，可通过把设计推力归一到 25 kN 复现。图中绿线是等温结果。','固定总流量时，首末推力为 26.63 与 22.91 kN。等推力耗油率增加 6.35%，正文写成 1.1%。'],
['第 30 页 · 表 8-3','同一组估计温度和压比下，按表 2-1 效率计算，8 行耗油率均不符。改用研究脚本效率后 8 行数值和偏差均相符。','注明实际参数与核心。偏差为 −8.1% 至 +10.4%，高涵道比组含 −8.1%，不能概括为全部在 ±3% 或 ±5% 内。']])
doc+="""
<h2 id="pr">总压比越过 48 后，耗油率是否回升？</h2>
<section><p>风扇压比固定为 1.85，增压级固定为 1.75，按目标总压比反算高压压气机压比。保持各效率、冷却比例和温度不变。报告自身这一行的最低点在 52，文字写在 48。原码在该行的最低采样点是 60，仍不能把它判为全局最优。</p>"""
doc+=matrix(['总压比']+oprs,[['PDF 表 7-3']+[a[3] for a in rows if a[:2]==['7-3','1.85']],['原码 sfc']+[f'{s:.5f}' for s in grid[1.85]],['原码 T*3 / K']+[f"{pr(a)['T3']:.1f}" for a in oprs]])
doc+="""
<p>36→48 的耗油率变化为 −4.65%，48→60 为 −3.75%。原码没有在此扫描中自动降低压气机效率或加大冷却气量。<a href="#g7-3">查看紫线与复算点</a></p></section>
<h2>表格与正文的其他差异</h2>
<section>
<p><b>第 5–9 页 · 输入和校核。</b> 来流总压 32899 Pa 可复现，式 1-7 中的乘数应为 1.52434。声速为 295.076 m/s。表 2-1 所列输入正确，建议补齐低压涡轮冷却气 5%、附件引气 1%、提取功 3 kJ/kg。表 2-2 的 7 个程序值均吻合，按未取整结果，涡轮落压比、耗油率偏差分别为 +0.32%、+0.12%。教材工况总推力为 36.293 kN，相对报告引用的 36.495 kN 为 −0.55%。</p>
<p><b>第 6 页 · 混合排气。</b> 原包缺少等压混合室计算。仅按页面数字计算，推力由 24.98 升至 25.59 kN 为 +2.44%，耗油率由 0.06798 到 0.06751 为 −0.69%，与正文的 −2.3% 不符。</p>
<p><b>第 9 页 · 对照组。</b> 只设 B=0、保留涡扇部件参数能得到 830.72 和 0.12397，与第 3 章单轴涡喷的输入不同。只设 Ma=0 得到 Fs=350.86、sfc=0.04143。经非设计点匹配后为 365.56 和 0.03902。第 9 页把两种结果混在了一起。</p>
<p><b>第 9–14 页 · 站位和尺寸。</b> 表 2-3、4-2 的站位值均能按精度复现，0、9、19 站使用静参数。第 11 页从 χ45 开始的部分式中值不一致，χ45 应为 0.91861，T*6 为 943.39 K，p*6 为 79357 Pa，p9 为 42453 Pa。表 5-1 两个喉道面积 0.1654、0.7982 m² 正确。表 5-2 有 3 项末位偏差，且表内没有注释所说的 16.49 kg/s 一行。</p>
<p><b>第 14–15 页 · 匹配方程。</b> 式 6-3 左边若表示内涵进口空气流量，应写作 χ4c·ṁc = A9·ρ9·V9。原码以 A9/单位内涵空气流量所需面积反推内涵流量，包含燃油和引气修正。式 6-5 引用的相似流量关系应指向式 6-2。</p>
<p><b>第 18–28 页 · 扫描。</b> 表 7-1、7-2、7-4、7-7、7-10 的选定数值全部复现。表 7-6 的 1500→1900 K 推力增幅为 37.79%，77.2% 对应约 1400→1900 K。表 7-8 的 1798→1900 K 耗油率增加 5.81%。表 7-10 中总压比 ±5% 引起耗油率变化 +0.83% 和 −0.79%，超过正文所说的 0.7%。</p>
<p><b>第 22、23、31 页 · 等推力效率排序。</b> 相对降低 3% 时，低压涡轮、风扇、高压涡轮、高压压气机、增压级分别使耗油率增加 1.699%、1.170%、1.074%、0.899%、0.271%。排序成立，正文数值需要换新。高压压气机等温变化为 −0.085%，正文写为 +0.105%。</p>
<p><b>第 25–26 页 · 耦合计算。</b> 表 7-7 给出的 1600、1700、1798 K 最低采样值分别为 0.06061、0.06085、0.06274。对应 B=7.5、8.5、8.5。后两者位于表格右端，不能直接推出区间外的最低点。</p>
<p><b>第 29–30 页 · 机型对照。</b> 按所列假设，CFM56-5C2 的 28.751 kN 和 0.07024 可以复现。表 8-3 复现用的风扇、增压级、高压压气机、高压涡轮、低压涡轮效率依次为 0.895、0.885、0.865、0.895、0.905。研究脚本本身调用变比热容 core2，直接运行会得到另一组结果。下表两列复算均调用主程序。</p>"""
doc+=matrix(['机型','估计温度/K','报告参考值','表 2-1 效率','研究脚本效率','后者偏差'],[[a[0],a[4],f'{a[5]:.4f}',f'{a[6]:.5f}',f'{a[8]:.5f}',f'{a[-1]:+.1f}%'] for a in engineRows])
doc+="""
<p><b>第 31–34 页 · 结论。</b> 表 9-1 与设计建议应同步修正。B 从 6.64 到 8，单位推力下降 9.63%，正文写约 5%。总压比从 36 到 40 的耗油率降幅为 1.71%，出口温度约 782.55 K。单因素降幅不能直接相加作为联合改进的证明。</p></section>
<h2 id="charts">13 张原图核对</h2><p>底图直接取自 PDF。按坐标轴和网格定位，粉色圆圈表示复算值，悬停可读数。栅格图只能检查绘制位置，精确差值请看数值明细。图 4-1 仅核对站位和图示，图 7-3 仅突出风扇压比 1.85 一行。</p>
<input type="checkbox" id="overlay" checked><div class="tools"><label for="overlay">显示复算点</label>　"""
doc+=' '.join(f'<a href="#g{i[1]}">{i[1]}</a>' for i in info)+'</div>'
doc+=''.join(card(*i) for i in info)
doc+='<h2 id="details">数值明细</h2><p>点击表号展开。按报告所示末位的半个单位判断，差异按复算值减报告值。末位舍入、输入假设与趋势反向的影响程度不同。汇总表选取可量化结论，两套机型输入分别列出。</p>'
for k,(ok,n) in counts.items():
    group=sorted([r for r in rows if r[0]==k],key=lambda r:r[6]=='一致')
    doc+=f'<details><summary>{k}　<em>{ok} / {n} 项相符</em></summary>'+matrix(headers[1:],[[*r[1:6],'<b class="'+('good' if r[6]=='一致' else 'bad')+'">'+r[6]+'</b>',r[7]] for r in group])+'</details>'
doc+=f"""<h2 id="scope">复算说明</h2><section>
<p>原始 ZIP 的 <code>主程序/core.py</code> 与 <code>enthalpy.py</code> 保持原样。默认学号 66，H=11.32 km，Ma=0.80，B=6.64，T*45=1798 K，总空气流量 126 kg/s。三级压比为 1.85 × 1.75 × 11.12，乘积为 36.001。F 为净推力，Fs 单位为 N/(kg/s)，sfc 单位为 kg/(N·h)。</p>
<p>第 3 章以 <code>test_book.py</code> 的 BOOK 为基准，覆盖高度、马赫数、燃烧室出口温度、进气恢复系数与流量。第 6 章使用 <code>build_all</code> 和 <code>OffDesign.solve</code>，19 个表列工况均为 matched，最大绝对残差 {max(resids):.2e}。第 7 章补齐报告网格，直接调用 <code>run_point</code>。等推力计算用二分调温，目标为未舍入的设计净推力。冷却气两路等分，附件引气保持 1%。20% 冷却时约 1942 K，超过焓表上限 1930 K，原码作了线性外推。</p>
<p>附录 B 所列 offdesign.py、compute_v2.py、build_v2.py 未随包提供，匹配器实际在 core.py。缺少报告所称独立站位校核脚本和混合排气实现，无法核实独立性、混合排气结果或全部原始出图过程。表 8-1 的额定推力和表 8-3 的外部参考值按报告引用处理，未作外部来源认证。收敛与图表一致性不能证明真实运行边界。</p></section>
<footer>版本核对 · SHA-256<br>ZIP　<code>{hashes[0]}</code><br>PDF　<code>{hashes[1]}</code></footer></main></html>"""
(out/'学号66_原码复核.html').write_text(doc,encoding='utf8')
pdf.close()
temp.cleanup()

