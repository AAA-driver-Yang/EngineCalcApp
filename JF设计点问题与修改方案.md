# JetForge 设计点问题清单与修改方案

> 数据来源：`D:\KSP FEAT\git-jet\JetForge.Test\OneProbe.cs`（`JF_PROBE=one`，一次进程只算一台机，排除跨机干扰）。
> 对照对象：课设软件 `D:\DSH\发动机原理课程设计`，设计参数 B=6.68 / OPR=42 / T45=1801 K / 总流量 153.6 kg/s / 巡航 11.34 km, Ma 0.80。
> 结论全部是单进程单机实测，未经多机同进程运行。

---

## 0. 一句话结论

**JF 的"设计点"不是匹配点，是标定点。** 它按几何把各部件压比、转速直接串算出来，不走转速-功率平衡迭代；真正做平衡的是 `OffDesign.Solve`。两者对同一台机、同一工况给出相差近 3 倍的流量。

**根因已经定位到一行**：`OffDesign.cs:890` 的换算流量律漏掉了设计点自身的换算比，把设计点的**物理流量**当**换算流量**用了。设计点在海平面时这个错误约 13%，设计点在巡航高度时是 2.84 倍——所以"设计点必须放海平面"不是工程选择，是被这个 bug 逼出来的。

---

## 1. 设计点与变工况不自洽（根因已定位到一行）

### 现象

同一台机（9 级 HPC、风扇 Ø1.76、B=6.68、T4=1801、设计点 H=11.34 km/Ma0.80），在**设计点条件本身**跑变工况全油门：

| 量 | 设计点 `Cycle.SolveDesignPoint` | 变工况 `OffDesign.Solve(11340, 0.80, throttle=1.0)` | 比值 |
|---|---|---|---|
| 总流量 mdot | 153.49 kg/s | 51.93 kg/s | 0.338 |
| 核心流量 | 19.99 kg/s | 6.79 kg/s | 0.34 |
| 推力 | 17.52 kN | 11.76 kN | 0.67 |
| 涵道比 | 6.68 | 6.65 | 1.00 |
| OPR | 35.61 | 32.16 | 0.90 |
| N1 / N2 | 100% / 100%（标定值） | **79.0% / 86.7%（解出值）** | — |

涵道比几乎不变 → 不是风扇/核心分流的问题；是**整机流量整体掉了 3 倍**，因为转速没到标定值。

### 为什么

- 设计点转速来自 `SpoolDynamics.DesignOmega(d)`（叶尖速度定），压比来自 `CompressorSpec` 的几何级负荷模型，两者**互不校验**。
- 变工况走扭矩平衡，同样的 T4=1801 只解出 N1 79%、N2 86.7%。
- 于是"设计点 100% 转速、153.5 kg/s"这个状态在变工况模型里**根本达不到**——要它达到得把 T4 加到 1801 以上。

### 已经排掉的两个嫌疑

| 嫌疑 | 实测 | 结论 |
|---|---|---|
| 风扇流量系数掉了 | `WcFrac = 0.9796`（几乎 1.0） | 排除。风扇本身的换算流量律正常 |
| 进气道口径不够 | `InletDiameter ×2` 后 mdot 只从 51.927 到 51.977 | 排除。且 `InletDiameter` 对涡扇本就不参与性能（见 §4） |

### 根因：换算流量律少了设计点换算比（已定位）

`OffDesign.cs:890`：

```csharp
double delta = pt1 / P0Sl;
double wcFrac = WcCapacityFrac(nc) / Math.Max(WcCapacityFrac(consts.NcDesign), 1e-3);
double mdotAirCorr = consts.MdotDAir * (delta / sqrtTheta) * wcFrac * flowCapScale
    * inl.FlowFactor;
```

而 `consts.MdotDAir` 的来源是 `OffDesign.cs:234`：

```csharp
c.MdotDAir = r.MdotAir;   // r.MdotAir 是设计点的【物理】流量，153.4935 kg/s
```

**问题**：`(delta / sqrtTheta)` 是"换算流量 → 物理流量"的系数。公式把它乘在**物理流量**上，等于重复换算一次。正确形式应该是：

```
mdot = MdotDAir × (delta/sqrtTheta) / (delta_design/sqrtTheta_design) × wcFrac × ...
```

**量级对得上**：

| 设计点位置 | `delta_design/sqrtTheta_design` | 缺失分母导致 | 实测比值 |
|---|---|---|---|
| 海平面（H=0, Ma=0） | ≈ 0.89 | 流量被低估 11% | 0.871 |
| 巡航（H=11.34 km, Ma=0.80） | ≈ 0.352 | 流量被低估 2.84 倍 | 0.338 |

### 裁决实验

把 `consts.MdotDAir` 手动乘系数后再跑变工况：

```
k=1.00 → mdot=51.927, F=11.760, opr=32.159, core=6.785
k=2.84 → mdot=137.850, F=24.951, opr=32.159, core=18.013
k=3.16 → mdot=138.090, F=24.988, opr=32.159, core=18.044   ← 饱和
k=3.20 → mdot=138.090, F=24.988, opr=32.159, core=18.044
```

`k=2.84` 正好是对应巡航设计点的补正系数，mdot 从 51.9 涨到 137.9（2.66 倍），方向和量级都对。

### 第二层：补正后卡在进气道喉道

`k` 到 2.84 以后饱和在 138.09 kg/s，比设计点的 153.49 还低 10%。此时瓶颈换成 `OffDesign.cs:910-917`：

```csharp
if (intk.Valid && intk.AvailableMassFlow > 0.0 && mdotAirCorr > intk.AvailableMassFlow * 1.0005)
{
    res.IntakeLimited = true;
    mdotAirCorr = intk.AvailableMassFlow;
}
```

即变工况的进气道喉道只放过 138 kg/s，而设计点过了 153.5——**设计点没有走这条限流检查**（`Cycle.SolveDesign` 与 `OffDesign.Solve` 的进气道处理不是同一段）。这是 §1 修完后的下一个待查点。

### 修改方法

1. 在 `DeriveDesignConstants`（`:234` 附近）把设计点的换算基准一起存下来：
   ```csharp
   c.MdotDAir = r.MdotAir;
   c.DeltaDesign = /* 设计点的 pt1/P0Sl */;
   c.SqrtThetaDesign = /* 设计点的 sqrt(T1/T0Sl) */;
   ```
   设计点位置已知（`d.DesignAlt`/`d.DesignMach`），用 `Gas.Isa` + 进气道恢复就能算出来。
2. `:890` 改成：
   ```csharp
   double mdotAirCorr = consts.MdotDAir * (delta / sqrtTheta)
                      / Math.Max(consts.DeltaDesign / consts.SqrtThetaDesign, 1e-6)
                      * wcFrac * flowCapScale * inl.FlowFactor;
   ```
3. 顺手把设计点的进气道限流检查补上（设计点也要过 `AvailableMassFlow` 这一关），否则第二层永远差 10%。

**验收**：同一台机，巡航设计点与同工况变工况全油门的 mdot 差 < 2%（现在是 0.338）。

### 反证：海平面设计就没这么离谱

同样一套几何，设计点放海平面（H=0, Ma=0, B=5.5, 目标 400 kg/s）：

| | 设计点 | 变工况 SLS 全油门 | 比值 |
|---|---|---|---|
| mdot | 400.0 | 348.57 | 0.871 |
| N2 | 100% | 94.66% | — |

比值 0.87 而不是 0.34。差别在于：海平面空气密度大，同样的叶尖速度能带动的换算流量与标定值接近；巡航密度只有 1/3.3，设计点在标定时用了 `FitInlet` 把直径撑到 1.8586 m 硬凑 153.6 kg/s，这个直径在变工况下根本用不上。

### 修改方法

**首选（改 JF）**：让 `Cycle.SolveDesign` 也走 `OffDesign` 的匹配迭代。把设计点定义为"给定 T4、给定几何、轴向匹配下的收敛点"，而不是"给定所有压比直接串算"。工程上等价于：设计点 = 在标定工况下调 `T4` 使 `N=100%` 的那次 `OffDesign.Solve`。

**次选（不改代码，改用法）**：设计点一律放海平面起飞，巡航靠变工况扫。已验证这条路自洽：海平面设计机在 11.34 km/Ma0.80 全油门给 OPR 41.70、F 31.57 kN、sfc 0.0664，与课设 27.4 kN / 0.0697 同量级。

**验收标准**：同一台机、同一工况，(设计点算一次) 与 (变工况在这个工况跑一次) 的 mdot 差 < 2%。

---

## 2. OPR 指定不了

### 现象

`Presets.FitPsi(d, 42.0)` 反复标定两轮（FitPsi → FitInlet → FitPsi → FitInlet），设计点 OPR 只到 **35.61**；再往上磨 PsiScale 也不动。

### 为什么

OPR 在 JF 里是**解出来的乘积**：风扇 1.60 × LPC × HPC，而 HPC 压比由级负荷模型 `PR/PRd = 1+(PRd−1)·nc^k`（k=2.45 轴流）配合叶尖速度算出。`FitPsi` 只能调 `PsiScale`（载荷系数），调到头也顶不到 42——除非加级数（我试过 9/11/13/15 级，级数越多 OPR 反而越低，因为每级压比被摊薄）。

### 修改方法

- 给 `CompressorSpec` 加 `DesignPressureRatioOverride`：指定了就跳过级负荷模型，直接按目标反算 `PsiScale` 或 `Stages`；指定不了就报"未达目标 42，实际 35.6"，不要静默。
- `FitPsi` 收敛失败时目前返回什么？建议返回 bool 并在 `CycleResult.Errors` 里挂一条，别让调用方以为成了。

### 影响

OPR 35.6 而非 42 → `sfc` 从课设的 0.0697 劣化到 **0.1130**（+62%），T3 从 793 K 掉到 733.6 K。**sfc 的差距主要不是 sfc 模型不准，是循环压比没上去。**

---

## 3. 涡轮导向器面积 ATurb 不是活跃约束

### 现象

`OffDesign.DeriveDesignConstants` 反解出 `c.ATurb = 0.019452`。把它手动乘 3.19 倍、再跑 `OffDesign.Solve(d, 11340, 0.80, 1.0, 0.0, c, 80)`：

```
k=1.00 → mdot=51.927, F=11.760, opr=32.159, core=6.785
k=3.19 → mdot=51.927, F=11.760, opr=32.159, core=6.785   ← 逐位相同
```

### 代码确认

`OffDesign.cs:581-600`：

```csharp
public static OffDesignResult Solve(EngineDesignData d, double alt, double mach,
                                    double throttle, double abFrac = 0.0,
                                    DesignConstants consts = null, ...)
{
    if (consts == null) consts = DeriveDesignConstants(d);   // 只在 null 时重算
    if (!consts.Ok) { ... return res; }
    if (consts.ATurb <= 0.0) { ... return res; }
```

**入参 `consts` 没有被覆盖**，只有 `ATurb <= 0` 时才提前返回。而 `:919` 确实写的是 `ChokedMassFlow(consts.ATurb, pt4, t4v2)`。

所以结论不是"参数被丢掉"，而是：**在这条计算路径上，涡轮流量已经被别的约束锁住了，`ATurb` 根本轮不到起作用**。核心流量实际由 `:890` 那条式子定：

```csharp
double mdotAirCorr = consts.MdotDAir * (delta / sqrtTheta) * wcFrac * flowCapScale
```

`wcFrac` 是风扇工作点的流量分数，它才是决定 0.34 的那个数。`ATurb` 对应的涡轮喉道壅塞检查在别处（`:242` 标定、`:919` 复核），但没形成闭环。

### 修改方法

把涡轮流量改成**由喉道面积正算、再与风扇需求取小**：`mdotCore = min(fanDemandCore, ChokedMassFlow(consts.ATurb, pt4, T4))`，两处不一致时报"涡轮喉道与风扇流量不匹配，差 x%"。这样 ATurb 才是一个能诊断的量，而不是标定完就闲置。

---

## 4. 进气口径 `InletDiameter` 不参与性能（有风扇时）

### 现象

`InletDiameter` 分别 ×1.0 / ×1.5 / ×2.0：

| k | inletD | 设计点 mdot | 变工况全油门 mdot |
|---|---|---|---|
| 1.0 | 1.8586 | 153.4935 | 51.927 |
| 1.5 | 2.7878 | 153.4935 | 51.973 |
| 2.0 | 3.7171 | 153.4935 | 51.977 |

设计点流量**纹丝不动**。

### 原因（设计如此，但名字误导）

`DesignSchema.cs:96` 写明这个字段的用途：

> `InletDiameter`「进气口径」，「**没有风扇时**用它算喉道面积」

有风扇时用 `Fan.Diameter`。所以改 `InletDiameter` 对涡扇无效是**正常行为**，不是 bug。真正的流量通道是 `OffDesign.cs:890`：

```csharp
double mdotAirCorr = consts.MdotDAir * (delta / sqrtTheta) * wcFrac * flowCapScale
```

- `MdotDAir` = 设计点流量（标定值）
- `wcFrac` = 当前工作点的流量分数
- `flowCapScale` 默认 1.0，配合 `capPasses` 做封顶迭代

### 真正要注意的两点

1. **`capPasses` 默认 0**，封顶迭代（`:1093` 那段递归）在默认调用下**不执行**。我在所有探针里都用默认值，等于从没启用过流量封顶。若想让"进气道供气不足"真的压住流量，调用方必须传 `capPasses > 0` 或让 `Solve` 内部自动跑。
2. `FitInlet(d, targetMdot)` 的实现（`Presets.cs:155-168`）是**对的**：它同时改 `InletDiameter`、`Fan.Diameter`、`CoreInletDiameter`，迭代 3 次，收敛判据 `|k−1| < 0.002`。所以巡航设计点 mdot 153.49 是它标出来的，没问题。我实验里"只改 InletDiameter 无效"是因为风扇机的流量由 `Fan.Diameter` 定——**这条不是 bug，是 schema 规定**（`DesignSchema.cs:96` 原文：「没有风扇时用它算喉道面积」）。

### 修改方法

- 设计点 mdot 由 `Fan.Diameter` 定，`FitInlet` 已正确处理，**不用改**。
- `Solve` 默认 `capPasses` 给 3，让封顶迭代默认生效（这样"捕获不足"才会真的压流量）。

---

## 5. HPT 单级落压比硬顶 3.00

### 现象

海平面 T4=1801、B=5.5 的设计点报：
> 「HPT 的单级落压比顶到 3.00 的极限：这一级的功被压比卡住，不是叶尖速度不够」

### 为什么

单级高压涡轮落压比 3.0 偏高（真机 CFM56 一级 HPT 约 1.8~2.2）。这个上限会把设计点推进"叶尖速度够、但压比先卡住"的分支，功抽不出来，后面 LPT 落温就少，整套循环效率偏低。注意 T4=1801 K 时单级 HPT 本来就不该承担 3.0——真机这个 T4 是靠两级 HPT 或者更高的冷却度撑的。

### 修改方法

- 上限从 3.00 降到 2.4，并让超限自动拆级（`Stages: 1 → 2`）而不是硬报错。
- 或者在设计点求解里加一个约束：单级 HPT 落压比 > 2.4 时，`DeriveDesignConstants` 自动把 HPT 级数加 1 再解。

---

## 6. 特性图缓存键不含热力状态（潜在坑）

### 现状

`CompressorChart.Signature(d, low)`（`:629-638`）：

```csharp
double sig = 17.0*d.DesignMach + 3.0*d.DesignAlt/1000.0;
sig = sig*1.7 + sp.Stages*13.0 + sp.TipOf(0)*101.0 + sp.HubTipRatio*37.0 + (sp.Vigv?5.0:0.0);
sig = sig*1.3 + d.Fan.Diameter*29.0;
```

**不含 T4 / BPR / T3**。两台机的 T4 差 250 K（1801 vs 1551）、BPR 不同，签名完全一样。

### 实测

我做了同进程先后跑的对照（`JF_TWO`、`JF_POLLUTE`）：

- 先跑 T4=1551 的机（OPR 15.23），再跑 T4=1801 的机 → 后者仍给 **35.61**，没被污染。
- 先跑一台 FitPsi 标定过的海平面机（OPR 31.91），再跑巡航机 → 仍是 35.61。

**这次没复现出来**，说明当前实现里缓存命中还依赖别的键（或每次重建）。但键的设计有缺陷是事实，改一行 `sig += d.Burner.ExitTemp * 0.37` 就能堵住。

### 为什么要提

我在 `CompareProbe.Run()` 里亲眼见过同一份 `Build(9,1.76,1.60,1801.0,6.68)` 在同一个进程里给出 OPR 35.61 和 22.9 两个值——不是缓存就是别的静态状态，没定位到。**只要存在这种"同参数不同答案"，任何对比报告都不可信。** 建议做成可复现性测试：同一台机在任意调用顺序下必须给同一个 OPR。

---

## 7. 两边模型的对照（用正确的用法）

JF 正确的用法（设计点放海平面起飞）：

| 工况 | 课设软件 | JetForge（设计点 H=0/Ma=0/T4=1801/B=5.5，FitPsi 36） |
|---|---|---|
| 设计点 | F 27.39 kN / sfc 0.0697 / OPR 41.99 / T3 793 K | F 146.32 kN / sfc 0.0384 / OPR 31.91 / mdot 400 |
| 11.34 km Ma0.80 全油门 | F 27.39 kN / sfc 0.0697 | F 31.57 kN / sfc 0.0664 / OPR **41.70** |
| 11.34 km Ma0.80 thr 0.85 | — | F 27.09 kN / sfc 0.0675 / OPR 33.76 |
| 11.34 km Ma0.80 thr 0.70 | — | F 20.57 kN / sfc 0.0679 / OPR 26.99 |
| SLS 全油门 | — | F 127.4 kN / sfc 0.0379 / OPR 28.96 |

**巡航满油门 JF 自己把 OPR 爬到 41.70——正好是课设的 42。** 推力 31.57 vs 27.39 kN、sfc 0.0664 vs 0.0697，差 15% 和 5%，在模型级误差内。**这说明 JF 在"设计点放海平面、巡航靠变工况"这条路上是对的，问题全在"设计点放巡航高度"这条路上。**

课设软件侧不用改这套逻辑——它的设计点和非设计点共用一套方程，H=11.34 km/Ma=0.80 下设计点 153.6 kg/s 与变工况自洽。要改的是报告措辞：**把"设计点 = 巡航高度、B=6.68、mdot 153.6"写清楚**，这本身就是课设的假设，不是误差。

---

## 8. 优先级建议

| 优先级 | 问题 | 工作量 | 影响面 |
|---|---|---|---|
| P0 | §1 换算律少设计点换算比 | **小（一行 + 两个字段）** | 全部下游结论 |
| P0 | §3 ATurb 不参与闭路 | 小（改成取小并报差值） | 涡轮匹配诊断 |
| P1 | §2 OPR override | 小（加一个字段） | sfc 精度 62% |
| P1 | §4 进气道硬约束（设计点也要过喉道） | 小（加校验） | 设计点真实性 |
| P2 | §5 HPT 落压比 | 小（改常量+自动拆级） | 海平面设计点 |
| P2 | §6 缓存键 | 一行 | 可复现性 |

**如果只做一件事**：做 P0 的 §1。它一修，巡航设计点自己就自洽了，"设计点必须放海平面"这条限制消失，§2/§4 的偏差也会跟着收窄。而且它是**一行改动 + 两个字段**，比看起来便宜得多。

---

## 附：复现命令

```bash
cd "/d/KSP FEAT/git-jet/JetForge.Test"
dotnet build JetForge.Test.csproj -c Release --nologo

# 巡航设计点（问题机）
JF_PROBE=one JF_ALT=11340 JF_MACH=0.8 JF_T4=1801 JF_BPR=6.68 JF_MDOT=153.6 JF_OPR=42 \
  ./bin/Release/net10.0/JetForge.Test

# 海平面设计点（正确用法）
JF_PROBE=one JF_ALT=0 JF_MACH=0 JF_T4=1801 JF_BPR=5.5 JF_MDOT=400 JF_OPR=36 \
  ./bin/Release/net10.0/JetForge.Test

# ATurb 是否被读取
JF_PROBE=one JF_ATURB=3.19 ...（与 JF_ATURB=1.0 对比，逐位相同即失效）

# 换算律裁决：乘上补正系数后流量是否回来
JF_PROBE=one JF_MDOTDAIR=2.84 ...
JF_PROBE=one JF_MDOTDAIR=3.16 ...

# 进气道是否限流
JF_PROBE=one JF_INLET=2.0 ...（mdot 不动即脱钩）
```
