# 发动机原理课程设计 —— 大涵道比双轴涡扇 + 单轴涡喷热力计算

原始数据按任务书公式确定：B = 6.68、T₄.₅\* = 1801 K、H = 11.34 km，Ma₀ = 0.80；内涵流量 20 kg/s。

设计点结果：推力 **27.39 kN**，耗油率 **0.06967 kg/(N·h)**，总增压比 **41.99**。

图形界面 v1.1 起分两个页签：**双轴涡扇**（大涵道比，分开/混合排气）与 **单轴涡喷**（教材 11.2 golden case，F=36 495 N）。

![双轴涡扇页](docs/ui_v11_turbofan.png)
![单轴涡喷页](docs/ui_v11_turbojet.png)

发行包：`release/EngineCalcApp-v1.1.0-win64.zip`（解压后双击 `EngineCalcApp/EngineCalcApp.exe`）。说明见 `release/RELEASE_NOTES.md` 与 `release/README.txt`。校验值见 `release/SHA256SUMS.txt`。

---

## 快速开始

**注意：PATH 上的 `python` 不是本项目用的解释器。** 依赖（matplotlib、python-docx）
装在下面这个 Python 3.12 里：

```
PY=C:/Users/sistine/.dsh/dsh-runtimes/dsh-next-primary-runtime/dependencies/python/python.exe
```

Windows 控制台要加 `PYTHONIOENCODING=utf-8`，否则中文输出是乱码。

```bash
export PYTHONIOENCODING=utf-8

# 设计点
$PY cli.py design                 # 涡扇设计点，全部站位
$PY cli.py design --config my.json   # 换一份配置算（参数全部来自 config/）
$PY cli.py turbojet               # 涡喷设计点（教材 11.2 算例）

# 非设计点
$PY cli.py offdesign --h 11.34 --ma 0.8 --t45 1500

# 敏感性（六项）
$PY cli.py sens

# 出图 + CSV（20 张图 + 9 个 CSV）
$PY cli.py export

# 图形界面
$PY gui.py

# 报告（26 页 docx）
$PY report/gen_report.py
```

## 图形界面（v1.1）

```bash
$PY gui.py
$PY gui.py --tab turbojet        # 直接打开单轴涡喷页
```

窗口顶部是两个**独立页签**：

| 页签 | 内容 |
|---|---|
| 双轴涡扇 | 分开排气 / 混合排气；核心 18 个参数 + 可展开的「高级参数」（总压恢复、机械效率、飞机引气、功率提取等）；4 张结果卡（推力 / 耗油率 / 涵道比 / 总压比）；站位表；性能明细；提示区 |
| 单轴涡喷 | 教材 11.2 设计点；13 个输入参数；4 张结果卡（推力 / 耗油率 / 单位推力 Fs / 喷口速度 V5）；教材印值对照表（5 项带偏差）；站位表（1-2-3-4-5 编号）；性能明细；导出结果 CSV |

界面改进：

- 窗口自适应当前屏幕（上限 1320×1020）；屏幕矮时自动收窄表格行数，不再切掉底部状态栏。
- 左侧参数区可滚动，底部「计算设计点 (F5)」按钮常驻；参数分组成白底卡片，悬停有说明。
- 结果卡从 3 张扩到 4 张（新增总压比；单轴涡喷页为 Fs / V5）。
- 性能明细改为两列表格，并改用结果字典里真实存在的键（旧版写死的那批键早已改名，所以旧界面只能看到几条）。
- 非法输入不再弹窗打断：出错的输入框标红，结果区上方给一行文字提示。
- F5 = 计算当前页；Ctrl+1 / Ctrl+2 = 切换页签。

无人值守验收参数：`--shot out/x.png`（配 `--tab turbofan|turbojet`）、`--selftest`（写 `out/selftest.log`）。

## 测试

```bash
$PY -m unittest discover -s tests -p "test_*.py"
```

70 项，分六个文件：

| 文件 | 项数 | 标定对象 |
|---|---|---|
| `tests/test_golden_turbojet.py` | 15 | 教材 11.2 单轴涡喷算例（F=36 495 N） |
| `tests/test_turbofan.py` | 16 | 教材 11.3 混排算例前五截面 + 守恒自洽 |
| `tests/test_offdesign.py` | 18 | **非设计点回代设计点**（N̄=1、B 不变、F/sfc 逐位相同） |
| `tests/test_mixing.py` | 6 | 混合排气 |
| `tests/test_config.py` | 6 | 配置文件与代码默认值不漂移 |
| `tests/test_gui_smoke.py` | 9 | 界面：双页签、涡喷 golden、改参数重算、非法输入、CSV 导出 |

`test_offdesign` 里那条回代测试是整个非设计点求解器最硬的证据：
把设计点当作工况喂进求解器，它必须自己走回 N̄_LP = N̄_HP = 1、B = 6.68，
且推力、耗油率、燃油流量与设计点完全一致。

## 目录

```
config/          设计点配置（JSON，改这里就改全项目的数）
engine/          计算核
  gases.py       工质物性（cp、γ、Hu）——注意 R 是 287 J，cp 是 1.005 kJ，别混
  atmos.py       标准大气（11 km 以上走同温层公式）
  gasdynamics.py 一维等熵流函数 q(λ)、f(λ)、π_cr、K
  nozzle.py      喷管（壅塞判据 + 亚临界反解 λ）
  turbojet.py    单轴涡喷设计点（教材 11.2 口径）
  turbofan.py    双轴涡扇设计点（教材 11.3 口径）
  offdesign.py   非设计点求解器（双轴功率平衡 + 三大壅塞约束）
  sensitivity.py 六项敏感性扫描
  config.py      加载 config/*.json → 计算核吃的参数字典
plots/           20 张图（figures_core 1~10，figures_extra 11~20）
report/          报告生成脚本、报告 docx、答辩要点
tests/           70 项单元测试（含 9 项界面冒烟）
gui.py           图形界面：双页签（双轴涡扇 / 单轴涡喷）
docs/            界面截图（v1.1）
release/         发行说明与发行 zip（zip 不入 git，见 release/RELEASE_NOTES.md）
out/figs/        图片输出
out/*.csv       数据输出（9 个）
决策记录.md       所有设计决定的权威记录（有分歧以它为准）
课程设计计划.md    执行计划与教材公式索引
```

## 参数放哪儿

所有设计点参数都在 `config/设计点配置.json`，JSON 里按「飞行条件 / 流量 / 循环参数 /
总压恢复 / 部件效率 / 冷却与引气」分组，下划线开头的键是给人看的注释，读的时候跳过。

```bash
$PY engine/config.py                                  # 打印当前配置
$PY cli.py design --config config/设计点配置.json       # 用指定配置算
```

`tests/test_config.py` 会逐个比对配置文件与 `engine/turbofan.py` 的 `DEFAULT`，
两边只要有一处不一致就报错——这是避免「看得是 6.68、算的是别的」的保险。

## 三条必须守住的口径

1. **推力是毛推力**，含压力项：`F = qm_g·V₅ + (p₅−p₀)·A₅ − qm·V₀`。
   漏掉压力项会低 25~30%。
2. **耗油率要扣引气**：`sfc = 3600·f·(1−v_col)/F_s`。引气被抽走冷涡轮，
   带走热量但不产生推力。不扣会差 11%。
3. **燃气段 γ = 1.33**，不是 1.4。喷管临界压比 1.8506（空气是 1.8929）。

## 已知局限

- **深度节流超出模型能力**：低空低速 + T₄.₅\* < 1300 K 时，简化模型会解出高压转子
  物理转速超 108% 的解。这是数学分支不是物理解（真实发动机靠放气、可调静子维持稳定）。
  程序里有物理有效性检查，遇到直接报错而不是返回假数。
- **没有真实部件特性图**：流量-压比-效率关系用「无量纲流量 ∝ N̄^m、压比 ∝ N̄^n」
  这套经验幂律，指数按同类发动机调。有真图会更准。
- **没有做混合排气定量对比**：混合室等压混合需要单独建模，加权平均会算错。
- **不含雷诺数效应、叶尖间隙、二次流。**

## 教材口径的两个坑

- 教材 11.2（涡喷）站位是 0-1-2-3-4-5，`T₃*` 是**涡轮进口**；
  教材 11.3（涡扇）站位是 0-2-22-13-3-4-45-4a-5-4c-6，`T₃*` 是**压气机出口**。
  同一个符号在不同节意思不同。
- 教材 11.3 自身有两处印刷矛盾：印的 f=0.0358 用它自己的公式反算是 0.0318；
  印的 T₄.₅=1477.77 K 反算是 1462 K。已写成测试钉住，防止有人拿书上的数来"修"代码。
