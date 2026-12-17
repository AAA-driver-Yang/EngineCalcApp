# 交接文档

> 写给下一个接手这份课设的人（或下一个我）。最后更新：2026-12-17 17:40

---

## 一、这是什么

《发动机原理》课程设计：一台大涵道比双轴分开排气涡扇发动机的热力计算，含设计点、非设计点特性、敏感性分析和机型对标。

工作区：`D:\DSH\发动机原理课程设计`

**全部计算由自编程序完成**，报告里的每个数都是程序现算的，没有一个是手填的。

---

## 二、当前状态

| 交付物 | 状态 | 位置 |
|---|---|---|
| Python 计算核 | ✅ 完成 | `engine/` |
| 测试 | ✅ 70 项全过（61 + 9 项界面冒烟） | `tests/` |
| CLI | ✅ 5 个子命令 | `cli.py` |
| GUI 面板 | ✅ **v1.1 双页签**：双轴涡扇 / 单轴涡喷 | `gui.py` |
| 热力图/特性图 22 张 | ✅ | `out/figs/` |
| 报告 30 页 | ✅ | `report/课程设计报告.docx` |
| 答辩要点 | ✅ 初稿 | `report/答辩要点.md` |
| 打包 exe | ✅ v1.1.0 | `dist/EngineCalcApp/` |
| 发行 zip | ✅ | `release/EngineCalcApp-v1.1.0-win64.zip` |
| 本地 git 仓库 | ✅ 已 init + 提交（未推送） | `.git/` |
| **手写报告** | ⬜ **用户自己做** | — |

---

## 三、设计点参数（记住这组数）

用户要求**核心流量 20 kg/s**（对应 CFM56 量级）。

```
原始数据（任务书给定）
  B   = 4 + 0.04N = 6.68         涵道比
  T45 = 1600 + 3N = 1801 K       燃烧室出口总温
  H   = 10 + 0.02N = 11.34 km    飞行高度（>11 km，同温层）
  Ma0 = 0.80                     飞行马赫数

设计点结果
  总增压比 41.99（风扇 1.70 × 增压级 1.70 × 高压压气机 14.53）
  推力     27.39 kN
  耗油率   0.06967 kg/(N·h) = 0.683 lb/(lbf·h)
  总流量   153.6 kg/s（内涵 20 + 外涵 133.6）
  燃油     0.530 kg/s，油气比 f = 0.03155

特征尺寸
  风扇直径    1.77 m      ← CFM56-5B 是 1.73 m，差 4 cm
  外涵喷口 A19 = 1.0632 m²，D = 1163 mm
  核心喷管 A9  = 0.1904 m²，D = 492 mm
```

**N 是学号后两位。报告里已经脱敏，不出现具体值，只留公式。**

---

## 四、几个必须知道的技术决定

### 1. 非设计点求解器：四个未知数，不是三个

```
未知数：n_LP（低压相似转速）、n_HP（高压相似转速）、B（涵道比）、φ（风扇流量比）
方程：
  ① φ 定义式            φ = (qm_c+qm_b)·√T*₂/p*₂ ÷ (m̄_fan,d · n_LP^0.8)
  ② 高压涡轮导向器壅塞   qm_4a·√T*_4a / p*_45 = K_HPT
  ③ 外涵喷口面积         qm_b = f(A₁₉, p*₁₃, T*₁₃, p₀)
  ④ 高压轴功率平衡       cp_g·qm_4a·ΔT*_HPT·η_mhp = cp_a·qm_c·(T*₄ − T*₃)
```

**关键历史**：最初照抄教材的「风扇堵塞线」约束 `qm_total·√T₂/p₂ = m̄·n_LP`，结果 0~2 km 整片无解。读了 Kurzke 的 TurboExpo 2025 教程（工作区有 PDF）第 82 页才明白：

> The fan operating line of a high bypass ratio turbofan is **dominated by the flow characteristics of the bypass nozzle**.

大涵道比涡扇的风扇工作线由外涵喷口决定，不是堵塞线。删掉那条约束、把 φ 放成未知数之后，全包线 585/589 可解。

**三个真实几何量（导向器喉道、A19、A9）一个都没放开**，全是固定值。

### 2. 油气比用查表法，不是等价比热

`engine/enthalpy.py` 存了空气和燃气的焓表（教材表 6-6），`air_fuel_ratio()` 按燃烧室进出口的等温焓差求 f。

- 教材 11.2 涡喷：f = 0.01650，教材印 0.01653（0.18%）；教材印的 0.0358 是印刷错误（按它自己的式子反算是 0.0318），报告里明确写了不拿它当基准
- 涡扇设计点：f = 0.03155

**曾经踩的坑**：涡喷改了查表法，涡扇和 offdesign 还留着旧简式，同一份报告两套算法。已统一。这一步让 sfc 从 0.07113 降到 0.06967（−2.1%），机型对标结论整个反过来。

### 3. 物理检查是警告，不是闸门

`_plausible()` 只检查数值有效性（转速>0、温度>0、有限值）。工程合理性（B 越界、超转、冷却失效、超声速进气道）全部进 `警告` 列表，界面底部逐条显示。

**教训**：原来 B < 0.50 是写死的判据，25 个起点全卡在那儿连 Newton 都没进，界面只报「无解」。**以后看到「无解」先怀疑判据，别先怀疑物理。**

### 4. 报告里所有"哪个影响最大"都从数据现算

曾经手写"高压压气机与高压涡轮效率影响最大"，表里明明是低压涡轮第一（0.85%）。现在这类结论全部 `sorted(D["eff"], key=|Δsfc|)` 现取。

---

## 五、十二轮扫描找出的问题（按类型）

| # | 问题 | 性质 |
|---|---|---|
| 1 | `fig15` 传了 `"b_d"` 而不是 `"B"`，整图每格都是同一个设计点 | 代码 bug |
| 2 | `Gm is not defined`——sed 误伤另一个函数 | 代码 bug |
| 3 | 涡喷/涡扇/非设计点三处油气比算法不一致 | 口径 |
| 4 | 推力单位 N / kN 混用（图 5 出现 140000 顶着"kN"） | 口径 |
| 5 | 同温层基准用教材 22700 而非 ISA 22632，11 km 处跳变 48.7 Pa | 物理 |
| 6 | Ma>0.9 无进气道激波损失模型，推力被高估 | 模型边界 |
| 7 | π_hpc>22 时"冷却气"比燃气还热，模型照样算完不吭声 | 模型边界 |
| 8 | 图 15 网格写死 4~8，B 改 3 时设计点落在图外 | 硬编码 |
| 9 | 设计点标记五处硬编码（fig01/04/05/06/15） | 硬编码 |
| 10 | `sweep_*` 内部调 `design_point(cfg)`，显式参数覆盖了全局配置 | 架构 |
| 11 | GUI 改参数后出图仍用默认值（`_cfg()` 没套 `active_config`） | 架构 |
| 12 | 表 1-1 跨页、表号跳号重号、公式编号重复 | 排版 |

**第 7 条是随机撒点撒出来的**——手动扫参数总会沿熟悉的维度走，300 组随机里 38% 是「能算出数、看着正常、物理上讲不通」。

---

## 六、目录结构

```
engine/
  gases.py        气体常数、比热、γ
  enthalpy.py     焓表 + 查表法油气比
  atmos.py        标准大气（注意 11 km 同温层分界）
  gasdynamics.py  气动函数 q(λ)、π(λ)、K
  nozzle.py       喷管（壅塞/亚临界）
  components.py   部件特性（π/n/η 随相似转速的幂律）
  turbojet.py     单轴涡喷（golden case 用）
  turbofan.py     双轴涡扇设计点 ★核心
  offdesign.py    非设计点求解器 ★核心
  mixing.py       等压混合室（分开/混合排气对比）
  sensitivity.py  六项敏感性扫描
plots/            出图（fig01~fig22）
scripts/          selfcheck / check_figdata / validate_engines / random_scan / gen_report
report/           报告生成器 + 输出 docx
tests/            61 项
config/           设计点配置 JSON
```

---

## 七、常用命令

```bash
PY="C:/Users/sistine/.dsh/dsh-runtimes/dsh-next-primary-runtime/dependencies/python/python.exe"

# 跑全部测试
for f in tests/test_*.py; do "$PY" "$f" 2>&1 | tail -1; done

# 物理自检（25 项）
"$PY" scripts/selfcheck.py

# 图与数据交叉校验（5 项）
"$PY" scripts/check_figdata.py

# 真实机型对标
"$PY" scripts/validate_engines.py

# 随机撒点找异常
"$PY" scripts/random_scan.py

# 重画全部图（先清 __pycache__，否则改了代码不生效）
find . -name "__pycache__" -type d -exec rm -rf {} +
"$PY" -c "from engine import turbofan; turbofan.set_active_config(None); from plots import figures_core as C, figures_extra as E
for m in (C,E):
    for n in dir(m):
        if n.startswith('fig'): getattr(m,n)()"

# 重生成报告
"$PY" report/gen_report.py

# 打包 exe（**先确认没有残留 EngineCalcApp 进程**，否则 PermissionError）
tasklist //FI "IMAGENAME eq EngineCalcApp.exe"
"$PY" -m PyInstaller --noconfirm --onedir --windowed --name EngineCalcApp \
      --add-data "config;config" --collect-submodules matplotlib \
      --exclude-module PyQt5 --exclude-module PySide2 --exclude-module PyQt6 gui.py
```

---

## 八、容易踩的坑（都踩过了）

1. **`__pycache__` 缓存**：改了 `plots/` 的代码不重画图，会以为是代码没生效。改完先删。
2. **打包被占用**：exe 还开着 → `PermissionError: [WinError 5] _contourpy.cp312-win_amd64.pyd`。精确 kill 后重来。
3. **heredoc 转义**：往 Python 文件里写 `\\n` 时，bash 那层会变成真换行，写进 f-string 直接语法错。用 `chr(10)` 或 r-string。
4. **`MultipleLocator` 不生效的假象**：图的刻度没变，先看是不是读的旧图（sha 对比）。
5. **matplotlib 中文**：`SimHei` 没有 U+0304（组合长音符），`N̄` 会掉成方框。用 `n_LP` / `n*` 代替。
6. **docx 里 `**粗体**`**：python-docx 不认 Markdown，原样印四个星号。必须过 `_rich()` 解析。
7. **表格跨页**：`tblHeader` 和段落的 `keep_with_next` 在 LibreOffice 渲染下都不可靠，最实在的办法是表前加分页。

---

## 九、还没做的

1. **手写报告**——用户自己做。报告是骨架 + 数据，红字标了 7 处【手推】必须自己推的式子。
2. **答辩要点**现在是初稿（`report/答辩要点.md`），可以再打磨，尤其是「为什么 B=6.68 不取更大」「OPR 为什么不能更高」这两问。
3. **附录 A 的适用范围表**（表 A-1）是十二轮扫描的汇总，如果继续扫参数，这张表要跟着更新。
4. 混合排气目前只算设计点，非设计点没做。

---

## 十、给下一个我

- 报告里的数字**全部现算**，别手填。手填过一次，改口径之后立刻过期。
- 看到「无解」先怀疑判据，别先怀疑物理。
- 改完代码要跑 `check_figdata.py`——它专门查「图上的数和 design_point() 不一致」。
- 用户要的是「能讲清楚为什么」，不是「数字漂亮」。CFM56-3C4 偏差 7%、OPR=42 导致核心喷管压力项占 42%，这些都写进报告当成分析点，不是掩盖。
- 这个课设的物理基准是 **教材第 11 章**，golden case 是 **11.2 单轴涡喷的 F=36495 N**，代码里 `test_golden_turbojet.py` 15 项锁着。

---

## 十一、2026-12-17：界面 v1.1（双页签 + 单轴涡喷独立页）

用户要求：界面优化，把单轴涡喷的计算独立成一个界面；完成后更新 exe、打发行 zip、建本地 git 仓库（稍后用户自己推送）。

- `gui.py` 重写为 `App` + `TurboFanTab` + `TurbojetTab`，`ttk.Notebook` 两个页签：「  双轴涡扇  」「  单轴涡喷  」。
- **单轴涡喷页**：教材 11.2 golden case 专属界面。13 个输入参数（GOLDEN_INPUT 里除未使用的 f_table 外全给了）、4 张结果卡（F / sfc / Fs / V5）、教材印值对照表（5 项带偏差，F=-0.23%）、站位表（1-2-3-4-5 编号，与涡扇不同）、性能明细、导出结果 CSV、保存/读取参数。
- **涡扇页**保留原有全部功能（分开/混合排气、参数输入、出图、CSV 导出），并加：可折叠「高级参数」（总压恢复、机械效率、飞机引气、功率提取、bp_on_lp_shaft 复选框）、第 4 张结果卡（总压比）、悬停说明、F5 计算 / Ctrl+1·2 切页。
- **修了旧细节栏的 stale 键**：旧版写死的「推力内涵 / 推力外涵 / Fs」等键在结果字典里已改名为 `F_内涵/F_外涵/Fs_总/涵道推力比`，旧界面看不到。现在直接遍历 `d["性能"]` 全部数值键。
- **布局**：窗口自适应屏幕（上限 1320×1020）。屏幕矮时 `_fit_heights()` 会把两页表格高度往下收（量 `notebook.winfo_reqheight()`，不是 `winfo_reqheight()`——后者在显式 geometry 下不跟着变）。左栏参数区可滚动，底部「计算设计点 (F5)」按钮常驻。
- 新增 `tests/test_gui_smoke.py`（9 项：双页签、涡扇默认值、改参数、非法输入标红、涡喷 golden、涡喷改参数、CSV 导出等）。全套 **70 项** 通过。
- 打包 `EngineCalcApp` v1.1.0 → `release/EngineCalcApp-v1.1.0-win64.zip`（含 `EngineCalcApp/` + `README.txt` + `RELEASE_NOTES.txt`）；zip 不进 git。
- 本地 git 仓库已 `git init` 并提交（**未加 remote、未 push**；用户手动推送）。
- 界面截图：`out/gui_v11_turbofan.png`、`out/gui_v11_turbojet.png`（副本在 `docs/`）。

要改界面从哪入手：字段表在 gui.py 顶部 `FIELDS / FIELDS_ADVANCED / TURBOJET_FIELDS`，悬停说明在 `TF_TIPS / TJ_TIPS`，样式在 `_setup_style`，卡片类 `Section` / `StatCard`，滚动容器 `ScrollFrame`。截图验收：`$PY gui.py --shot out/x.png --tab turbojet`；重新打包：`$PY -m PyInstaller --noconfirm EngineCalcApp.spec`。
